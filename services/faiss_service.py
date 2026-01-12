import os
import io
import cv2
import faiss
import pickle
import numpy as np
from typing import List, Tuple, Dict, Optional
from sqlalchemy.orm import Session

from core.config import settings
from core.logger import logger
from dependencies.rustfs_client import rustfs_client  # 复用单例RustFS客户端


class RustFSSIFTFAISSBuilder:
    """基于RustFS的SIFT+FAISS索引构建工具（适配FastAPI）"""

    def __init__(self):
        # 复用全局单例RustFS客户端（避免重复创建连接）
        self.rustfs_client = rustfs_client

        # 验证RustFS连接
        if not self.rustfs_client.check_connection():
            raise RuntimeError("RustFS 连接失败，请检查配置")

        # 初始化SIFT检测器（指定非免费版，避免版本兼容问题）
        try:
            self.sift = cv2.SIFT_create()
        except Exception as e:
            logger.error(f"SIFT初始化失败，请安装opencv-contrib-python: {e}")
            raise

        # FAISS索引相关（懒加载）
        self.index: Optional[faiss.Index] = None
        self.feature2img: Dict[int, str] = {}  # 特征索引 -> RustFS对象路径
        self.feature_counter = 0

        # 加载预构建的索引（程序启动时自动加载）
        self.load_index(settings.FAISS_INDEX_SAVE_DIR)

    def extract_sift_from_bytes(self, img_bytes: bytes) -> np.ndarray:
        """
        从二进制数据提取SIFT特征（128维）
        Args:
            img_bytes: 图片二进制数据
        Returns:
            128维SIFT特征矩阵 (n, 128)
        """
        try:
            # 二进制数据转灰度图
            nparr = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_GRAYSCALE)

            if img is None:
                raise ValueError("无法解码图片二进制数据")

            # 提取SIFT特征
            kp, des = self.sift.detectAndCompute(img, None)

            if des is None or len(des) == 0:
                raise RuntimeError("未提取到SIFT特征")

            # 转换为FAISS要求的float32格式
            des = des.astype(np.float32)
            return des

        except Exception as e:
            logger.error(f"特征提取失败: {e}", exc_info=True)
            raise

    def list_rustfs_images(self, bucket_name: str = None, prefix: str = None) -> List[str]:
        """
        列出RustFS桶中指定前缀下的图片文件（过滤jpg/png/jpeg格式）
        Args:
            bucket_name: RustFS桶名称（默认使用配置中的敏感图片桶）
            prefix: 文件前缀（默认使用配置中的前缀）
        Returns:
            符合条件的图片对象Key列表
        """
        # 使用配置默认值
        bucket_name = bucket_name or settings.SENSITIVE_IMAGE_BUCKET
        prefix = prefix or settings.SENSITIVE_IMAGE_PREFIX

        # 列出桶内指定前缀下的所有对象
        objects = self.rustfs_client.list_objects(
            bucket_name=bucket_name,
            prefix=prefix,
            max_keys=10000  # 可通过配置扩展
        )

        # 过滤图片格式
        img_suffixes = ['.jpg', '.jpeg', '.png']
        img_keys = [
            obj['key'] for obj in objects
            if any(obj['key'].lower().endswith(suffix) for suffix in img_suffixes)
        ]

        # 无有效图片时抛异常
        if not img_keys:
            raise ValueError(
                f"桶 {bucket_name}（前缀：{prefix or '无'}）中未找到jpg/jpeg/png格式的图片"
            )

        logger.info(f"✅ 在桶 {bucket_name} 找到 {len(img_keys)} 张图片（前缀：{prefix or '无'}）")
        return img_keys

    def batch_extract_features(self, bucket_name: str = None, prefix: str = None) -> Tuple[np.ndarray, Dict[int, str]]:
        """
        批量从RustFS提取图片特征
        Args:
            bucket_name: 桶名称（默认配置值）
            prefix: 图片前缀（默认配置值）
        Returns:
            所有特征矩阵 + 特征索引到图片路径的映射
        """
        bucket_name = bucket_name or settings.SENSITIVE_IMAGE_BUCKET
        prefix = prefix or settings.SENSITIVE_IMAGE_PREFIX

        # 1. 列出所有图片
        img_keys = self.list_rustfs_images(bucket_name, prefix)

        all_features = []
        feature2img = {}

        # 2. 遍历提取特征
        for img_key in img_keys:
            try:
                # 下载图片到内存
                download_result = self.rustfs_client.download_to_memory(
                    bucket_name=bucket_name,
                    object_name=img_key
                )

                if not download_result['success']:
                    logger.error(f"下载失败: {img_key} | {download_result['error']}")
                    continue

                # 提取特征
                img_bytes = download_result['data']
                features = self.extract_sift_from_bytes(img_bytes)

                # 记录映射关系
                for _ in range(len(features)):
                    feature2img[self.feature_counter] = f"{bucket_name}/{img_key}"
                    self.feature_counter += 1

                all_features.append(features)
                logger.info(f"✅ 处理完成: {img_key} | 特征数: {len(features)}")

            except Exception as e:
                logger.error(f"处理图片失败: {img_key} | {e}", exc_info=True)
                continue

        if not all_features:
            raise RuntimeError("未提取到任何有效特征")

        # 拼接特征矩阵
        all_features = np.vstack(all_features)
        logger.info(f"\n📊 特征提取统计:")
        logger.info(f"   有效图片数: {len(set(feature2img.values()))}")
        logger.info(f"   总特征数: {len(all_features)}")
        logger.info(f"   特征维度: {all_features.shape[1]}")

        return all_features, feature2img

    def build_faiss_index(self, features: np.ndarray, index_type: str = None) -> faiss.Index:
        """
        构建FAISS索引（支持余弦相似度）
        Args:
            features: SIFT特征矩阵 (n, 128)
            index_type: 索引类型（默认使用配置值）
        Returns:
            FAISS索引对象
        """
        index_type = index_type or settings.FAISS_INDEX_TYPE.lower()
        dim = 128  # SIFT固定128维

        if index_type == "cosine":
            # 余弦相似度：归一化 + 内积
            faiss.normalize_L2(features)
            nlist = min(100, int(np.sqrt(len(features))))  # 自适应聚类数
            index = faiss.IndexIVFFlat(
                faiss.IndexFlatIP(dim),
                dim,
                nlist,
                faiss.METRIC_INNER_PRODUCT
            )
            index.train(features)  # IVF索引必须训练

        elif index_type == "flat":
            # 暴力检索（小数据量）
            index = faiss.IndexFlatL2(dim)

        else:
            raise ValueError(f"不支持的索引类型: {index_type}（仅支持cosine/flat）")

        # 添加特征到索引
        index.add(features)
        logger.info(f"✅ FAISS索引构建完成 | 类型: {index_type} | 特征数: {index.ntotal}")
        return index

    def save_index(self, index: faiss.Index, feature2img: Dict[int, str], save_dir: str = None):
        """
        保存FAISS索引和映射关系到本地
        Args:
            index: FAISS索引对象
            feature2img: 特征-图片映射
            save_dir: 保存目录（默认使用配置值）
        """
        save_dir = save_dir or settings.FAISS_INDEX_SAVE_DIR
        os.makedirs(save_dir, exist_ok=True)

        # 保存索引文件
        index_path = os.path.join(save_dir, "faiss_index.bin")
        faiss.write_index(index, index_path)

        # 保存映射关系
        mapping_path = os.path.join(save_dir, "feature2img.pkl")
        with open(mapping_path, "wb") as f:
            pickle.dump(feature2img, f)

        logger.info(f"\n💾 索引保存完成:")
        logger.info(f"   索引文件: {index_path}")
        logger.info(f"   映射文件: {mapping_path}")

    def load_index(self, index_dir: str = None):
        """
        加载预构建的FAISS索引（程序启动时自动调用）
        Args:
            index_dir: 索引目录（默认使用配置值）
        """
        index_dir = index_dir or settings.FAISS_INDEX_SAVE_DIR
        index_path = os.path.join(index_dir, "faiss_index.bin")
        mapping_path = os.path.join(index_dir, "feature2img.pkl")

        try:
            # 检查文件是否存在
            if not os.path.exists(index_path) or not os.path.exists(mapping_path):
                logger.warning(f"索引文件不存在（{index_dir}），请先执行索引构建")
                return

            # 加载索引和映射
            self.index = faiss.read_index(index_path)
            with open(mapping_path, "rb") as f:
                self.feature2img = pickle.load(f)

            logger.info(f"✅ FAISS索引加载成功 | 特征数: {self.index.ntotal}")

        except Exception as e:
            logger.error(f"索引加载失败: {e}", exc_info=True)
            raise

    def run_build(self, bucket_name: str = None, prefix: str = None, index_type: str = None):
        """
        一键执行索引构建流程（适配配置默认值）
        Args:
            bucket_name: 桶名称
            prefix: 图片前缀
            index_type: 索引类型
        """
        logger.info("===== 开始构建敏感图片FAISS索引 =====")

        # 1. 批量提取特征
        features, feature2img = self.batch_extract_features(bucket_name, prefix)

        # 2. 构建索引
        index = self.build_faiss_index(features, index_type)

        # 3. 保存索引
        self.save_index(index, feature2img)

        # 4. 加载新索引到内存
        self.index = index
        self.feature2img = feature2img

        logger.info("===== 索引构建完成 =====")

    # def search_sensitive_image(self, query_img_bytes: bytes, top_k: int = None) -> List[Dict]:
    #     """
    #     检索相似敏感图片（核心接口，供业务调用）, 基于最相似的特征点计算相似度
    #     Args:
    #         query_img_bytes: 查询图片二进制数据
    #         top_k: 固定返回1张
    #     Returns:
    #         相似图片列表（含路径、相似度、距离）
    #     """
    #     # 校验索引是否加载
    #     if self.index is None:
    #         raise RuntimeError("FAISS索引未加载，请先构建或加载索引")
    #
    #     top_k = top_k or settings.FAISS_TOP_K
    #
    #     # 1. 提取查询图片特征
    #     query_features = self.extract_sift_from_bytes(query_img_bytes)
    #     if settings.FAISS_INDEX_TYPE == "cosine":
    #         faiss.normalize_L2(query_features)  # 余弦相似度需归一化
    #
    #     # 2. 检索相似特征
    #     distances, indices = self.index.search(query_features, top_k)
    #
    #     # 3. 解析并去重结果
    #     results = []
    #     for i in range(len(indices)):
    #         for j in range(top_k):
    #             feature_idx = indices[i][j]
    #             if feature_idx == -1:  # 无匹配结果
    #                 continue
    #
    #             distance = distances[i][j]
    #             img_path = self.feature2img.get(feature_idx, "")
    #             if not img_path:
    #                 continue
    #
    #             # 转换为相似度得分（0-1，越高越相似）
    #             if settings.FAISS_INDEX_TYPE == "cosine":
    #                 similarity = 1 - (distance / 2)  # 归一化L2距离转余弦相似度
    #             else:
    #                 similarity = 1 / (1 + distance)  # L2距离转相似度
    #
                # if (settings.FAISS_INDEX_TYPE == "cosine" and similarity < settings.FAISS_SIMILARITY_THRESHOLD_COS) or \
                #         (settings.FAISS_INDEX_TYPE != "cosine" and similarity > settings.FAISS_SIMILARITY_THRESHOLD_FLAT):
                #     continue
                # results.append({
                #     "rustfs_path": img_path,
                #     "similarity": round(similarity, 4),
                #     "distance": round(distance, 4)
                # })
    #
    #     # 去重 + 按相似度降序排序
    #     results = list({r['rustfs_path']: r for r in results}.values())
    #     results.sort(key=lambda x: x['similarity'], reverse=True)
    #
    #     logger.info(f"✅ 敏感图片检索完成 | 匹配结果数: {len(results)}")
    #
    #     return results[:1]

    def search_sensitive_image(self, query_img_bytes: bytes, top_k: int = None) -> List[Dict]:
        """
        检索相似敏感图片（
        新增：按“匹配特征点数量（投票）+ 相似度”排序，精准找到最相似图片
        Args:
            query_img_bytes: 查询图片二进制数据
            top_k: 每个特征点匹配的候选数（仅作用于特征点层，最终固定返回1张）
        Returns:
            相似图片列表（固定返回1张，含路径、相似度、距离、匹配特征点数）
        """
        # 校验索引是否加载
        if self.index is None:
            raise RuntimeError("FAISS索引未加载，请先构建或加载索引")

        # top_k仅作用于“每个特征点的匹配候选数”，不再控制返回图片数
        top_k = top_k or settings.FAISS_TOP_K

        # 1. 提取查询图片特征
        query_features = self.extract_sift_from_bytes(query_img_bytes)
        if settings.FAISS_INDEX_TYPE == "cosine":
            faiss.normalize_L2(query_features)  # 余弦相似度需归一化

        # 2. 检索相似特征（top_k仅控制每个特征点的匹配候选数）
        distances, indices = self.index.search(query_features, top_k)

        # 3. 第一步：收集所有匹配结果，统计每个图片的匹配特征点数量（投票）
        img_match_info = {}  # key: 图片路径, value: {count: 匹配次数, distances: [距离列表], similarities: [相似度列表]}
        for i in range(len(indices)):  # 遍历查询图片的每个SIFT特征点
            for j in range(top_k):  # 遍历每个特征点的top_k匹配结果
                feature_idx = indices[i][j]
                if feature_idx == -1:  # 无匹配结果
                    continue

                # 计算距离和相似度
                distance = distances[i][j]
                if settings.FAISS_INDEX_TYPE == "cosine":
                    similarity = 1 - (distance / 2)  # 余弦相似度（0-1）
                else:
                    similarity = 1 / (1 + distance)  # L2距离转相似度（0-1）

                # 获取图片路径
                img_path = self.feature2img.get(feature_idx, "")
                if not img_path:
                    continue

                # 统计匹配次数 + 收集距离/相似度
                if img_path not in img_match_info:
                    img_match_info[img_path] = {
                        "count": 0,
                        "distances": [],
                        "similarities": []
                    }
                img_match_info[img_path]["count"] += 1  # 核心：统计匹配特征点数量
                img_match_info[img_path]["distances"].append(distance)
                img_match_info[img_path]["similarities"].append(similarity)

        # 4. 第二步：整理结果（按匹配次数降序，再按平均相似度降序）
        results = []
        for img_path, info in img_match_info.items():
            # 计算该图片的平均距离、平均相似度（更客观）
            avg_distance = round(np.mean(info["distances"]), 4)
            avg_similarity = round(np.mean(info["similarities"]), 4)
            if (settings.FAISS_INDEX_TYPE == "cosine" and avg_similarity < settings.FAISS_SIMILARITY_THRESHOLD_COS) or \
                    (settings.FAISS_INDEX_TYPE != "cosine" and avg_similarity > settings.FAISS_SIMILARITY_THRESHOLD_FLAT):
                continue
            results.append({
                "rustfs_path": img_path,
                "match_feature_count": info["count"],  # 匹配的特征点数量（核心指标）
                "avg_similarity": avg_similarity,  # 平均相似度
                "avg_distance": avg_distance,  # 平均距离
                "max_similarity": round(max(info["similarities"]), 4),  # 最高相似度
            })

        # 5. 排序：先按匹配特征点数量（投票数）降序，再按平均相似度降序
        results.sort(key=lambda x: (x["match_feature_count"], x["avg_similarity"]), reverse=True)

        # 6. 最终返回：只返回1张匹配特征点最多的图片（无结果则返回空列表）
        final_result = results[:1] if results else []
        logger.info(
            f"✅ 敏感图片检索完成 | 匹配到{len(results)}张图片 | 最终返回{len(final_result)}张（匹配特征点：{final_result[0]['match_feature_count'] if final_result else 0}个）")
        return final_result




# ==================== 全局单例实例（供业务调用） ====================
faiss_builder = RustFSSIFTFAISSBuilder()
faiss_builder.run_build("sensitiveimage")