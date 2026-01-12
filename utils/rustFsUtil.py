#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RustFS Python 客户端工具类
兼容 S3 API
"""
import json
import os
import io
import hashlib
import logging
import mimetypes
from typing import Dict, List, Optional, Union, BinaryIO, Iterator
from datetime import datetime
from pathlib import Path
from functools import wraps
import time

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from tqdm import tqdm

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def handle_s3_errors(func):
    """处理 S3 错误的装饰器"""

    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ClientError as e:
            error_code = e.response['Error']['Code']
            error_msg = e.response['Error']['Message']
            logger.error(f"S3 错误 [{error_code}]: {error_msg}")
            raise
        except Exception as e:
            logger.error(f"操作失败: {e}")
            raise

    return wrapper


class RustFSClient:
    """RustFS 客户端工具类（兼容 S3 API）"""

    def __init__(self,
                 endpoint: str = "http://localhost:9000",
                 access_key: str = "admin",
                 secret_key: str = "password123",
                 region: str = "us-east-1",
                 secure: bool = False):
        """
        初始化 RustFS 客户端

        Args:
            endpoint: RustFS 服务器地址
            access_key: 访问密钥
            secret_key: 秘密密钥
            region: 区域名称
            secure: 是否使用 HTTPS
        """
        self.endpoint = endpoint
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.secure = secure

        # 创建 S3 客户端
        self.s3_client = boto3.client(
            's3',
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(
                s3={'addressing_style': 'path'},
                signature_version='s3v4',
                connect_timeout=30,
                read_timeout=60,
                retries={'max_attempts': 3}
            ),
            use_ssl=secure
        )

        # 创建 S3 资源（用于高级操作）
        self.s3_resource = boto3.resource(
            's3',
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(signature_version='s3v4'),
            use_ssl=secure
        )

        logger.info(f"RustFS 客户端初始化完成: {endpoint}")

    def check_connection(self) -> bool:
        """
        检查连接是否正常

        Returns:
            连接状态
        """
        try:
            # 尝试列出桶来测试连接
            response = self.s3_client.list_buckets()
            logger.info("✅ RustFS 连接正常")
            return True
        except Exception as e:
            logger.error(f"❌ RustFS 连接失败: {e}")
            return False

    @handle_s3_errors
    def list_buckets(self) -> List[Dict]:
        """
        列出所有桶

        Returns:
            桶信息列表
        """
        response = self.s3_client.list_buckets()

        buckets = []
        # 如果 response 中没有 Buckets 这个键，就用空列表 [] 作为默认值，避免遍历时报错
        for bucket in response.get('Buckets', []):
            buckets.append({
                'name': bucket['Name'],
                'creation_date': bucket['CreationDate'],
                'arn': f"arn:aws:s3:::{bucket['Name']}"
            })

        logger.info(f"找到 {len(buckets)} 个桶")
        return buckets

    def create_bucket(self, bucket_name):
        try:
            # 1. 创建桶，仅保留 ACL 和区域配置（移除 PutPublicAccessBlock 调用）
            response = self.s3_client.create_bucket(
                Bucket=bucket_name,
                ACL='public-read',  # 仅保留 ACL 配置
                CreateBucketConfiguration={
                    'LocationConstraint': self.region
                }
            )
            print(f"桶 {bucket_name} 创建成功，响应：{response}")

            # 2. 尝试关闭公有访问限制（增加异常捕获，兼容不支持该接口的存储）
            try:
                self.s3_client.put_public_access_block(
                    Bucket=bucket_name,
                    PublicAccessBlockConfiguration={
                        'BlockPublicAcls': False,
                        'IgnorePublicAcls': False,
                        'BlockPublicPolicy': False,
                        'RestrictPublicBuckets': False
                    }
                )
                print(f"桶 {bucket_name} 的公有访问限制已关闭")
            except Exception as e:
                # 捕获 PutPublicAccessBlock 不支持的错误，仅打印提示，不中断流程
                if "NotImplemented" in str(e) or "PutPublicAccessBlock is not implemented" in str(e):
                    print(f"提示：当前存储服务不支持 PutPublicAccessBlock 接口，已跳过该步骤（不影响桶创建）：{e}")
                else:
                    # 其他错误仍抛出，避免隐藏问题
                    raise e

            return True

        except Exception as e:
            print(f"创建桶失败：{str(e)}")
            # 增加更详细的错误分类提示
            if "BucketAlreadyOwnedByYou" in str(e):
                print(f"提示：桶 {bucket_name} 已存在，可直接使用")
                return True  # 桶已存在时返回 True，避免后续流程报错
            return False

    @handle_s3_errors
    def delete_bucket(self, bucket_name: str, force: bool = False) -> Dict:
        """
        删除桶

        Args:
            bucket_name: 桶名称
            force: 是否强制删除非空桶

        Returns:
            删除结果
        """
        try:
            if force:
                # 先删除桶内所有对象
                self.empty_bucket(bucket_name)

            self.s3_client.delete_bucket(Bucket=bucket_name)

            logger.info(f"🗑️ 桶删除成功: {bucket_name}")
            return {'success': True, 'bucket_name': bucket_name}

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchBucket':
                logger.warning(f"桶 '{bucket_name}' 不存在")
                return {'success': False, 'error': 'Bucket not found'}
            elif error_code == 'BucketNotEmpty':
                logger.error(f"桶 '{bucket_name}' 非空，使用 force=True 强制删除")
                return {'success': False, 'error': 'Bucket not empty'}
            else:
                raise

    @handle_s3_errors
    def empty_bucket(self, bucket_name: str) -> Dict:
        """
        清空桶内所有对象

        Args:
            bucket_name: 桶名称

        Returns:
            清空结果
        """
        try:
            # 获取桶内所有对象
            objects = []
            paginator = self.s3_client.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=bucket_name):
                if 'Contents' in page:
                    objects.extend([obj['Key'] for obj in page['Contents']])

            # 批量删除对象
            if objects:
                # 每批最多1000个对象
                for i in range(0, len(objects), 1000):
                    batch = objects[i:i + 1000]
                    delete_objects = [{'Key': key} for key in batch]

                    self.s3_client.delete_objects(
                        Bucket=bucket_name,
                        Delete={'Objects': delete_objects}
                    )

                logger.info(f"清空桶 '{bucket_name}'，删除 {len(objects)} 个对象")

            return {
                'success': True,
                'bucket_name': bucket_name,
                'deleted_count': len(objects)
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchBucket':
                return {'success': False, 'error': 'Bucket not found'}
            else:
                raise

    @handle_s3_errors
    def upload_file(self,
                    bucket_name: str,
                    file_path: str,
                    object_name: str = None,
                    metadata: Dict = None,
                    acl: str = 'public-read',
                    content_type: str = None) -> Dict:
        """
        上传文件到 RustFS

        Args:
            bucket_name: 桶名称
            file_path: 本地文件路径
            object_name: 对象名称（默认为文件名）
            metadata: 自定义元数据
            acl: 访问权限
            content_type: 内容类型

        Returns:
            上传结果
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        self.create_bucket(bucket_name);

        # 如果没有指定对象名，使用文件名
        if object_name is None:
            object_name = os.path.basename(file_path)

        # 如果没有指定内容类型，自动检测
        if content_type is None:
            content_type, _ = mimetypes.guess_type(file_path)
            if content_type is None:
                content_type = 'application/octet-stream'

        # 计算文件哈希
        file_hash = self._calculate_file_hash(file_path)
        file_size = os.path.getsize(file_path)

        try:
            # 添加上传时间戳到元数据
            if metadata is None:
                metadata = {}

            metadata.update({
                'x-amz-meta-upload-time': datetime.now().isoformat(),
                'x-amz-meta-file-hash': file_hash,
                'x-amz-meta-original-filename': os.path.basename(file_path)
            })

            # 上传文件（带进度条）
            with tqdm(total=file_size, unit='B', unit_scale=True, desc=f"上传 {object_name}") as pbar:
                def upload_progress(chunk):
                    pbar.update(chunk)

                self.s3_client.upload_file(
                    Filename=file_path,
                    Bucket=bucket_name,
                    Key=object_name,
                    ExtraArgs={
                        'ACL': acl,
                        'ContentType': content_type,
                        'Metadata': metadata
                    },
                    Callback=upload_progress
                )

            # 获取文件URL
            file_url = self.get_file_url(bucket_name, object_name)

            logger.info(f"✅ 文件上传成功: {object_name} ({file_size} bytes)")

            return {
                'success': True,
                'bucket': bucket_name,
                'object_name': object_name,
                'file_size': file_size,
                'file_hash': file_hash,
                'content_type': content_type,
                'file_url': file_url,
                'etag': file_hash
            }

        except Exception as e:
            logger.error(f"上传文件失败: {e}")
            return {'success': False, 'error': str(e)}

    @handle_s3_errors
    def upload_data(self,
                    bucket_name: str,
                    data: bytes,
                    object_name: str,
                    content_type: str = 'application/octet-stream',
                    metadata: Dict = None) -> Dict:
        """
        上传二进制数据到 RustFS

        Args:
            bucket_name: 桶名称
            data: 二进制数据
            object_name: 对象名称
            content_type: 内容类型
            metadata: 自定义元数据

        Returns:
            上传结果
        """
        self.create_bucket(bucket_name);
        try:
            # 计算数据哈希
            data_hash = hashlib.md5(data).hexdigest()
            data_size = len(data)

            # 创建内存文件对象
            data_stream = io.BytesIO(data)

            # 添加上传时间戳到元数据
            if metadata is None:
                metadata = {}

            metadata.update({
                'x-amz-meta-upload-time': datetime.now().isoformat(),
                'x-amz-meta-data-hash': data_hash
            })

            # 上传数据
            self.s3_client.upload_fileobj(
                Fileobj=data_stream,
                Bucket=bucket_name,
                Key=object_name,
                ExtraArgs={
                    'ContentType': content_type,
                    'Metadata': metadata,
                    'ACL': 'public-read',
                }
            )

            # 获取文件URL
            file_url = self.get_file_url(bucket_name, object_name)

            logger.info(f"✅ 数据上传成功: {object_name} ({data_size} bytes)")

            return {
                'success': True,
                'bucket': bucket_name,
                'object_name': object_name,
                'data_size': data_size,
                'data_hash': data_hash,
                'content_type': content_type,
                'file_url': file_url
            }

        except Exception as e:
            logger.error(f"上传数据失败: {e}")
            return {'success': False, 'error': str(e)}

    @handle_s3_errors
    def download_file(self,
                      bucket_name: str,
                      object_name: str,
                      save_path: str = None) -> Dict:
        """
        从 RustFS 下载文件

        Args:
            bucket_name: 桶名称
            object_name: 对象名称
            save_path: 本地保存路径（默认为当前目录）

        Returns:
            下载结果
        """
        try:
            # 如果没有指定保存路径，使用对象名
            if save_path is None:
                save_path = object_name

            dir_name = os.path.dirname(save_path)
            # 只有当目录名非空时，才创建目录（避免空字符串问题）
            if dir_name:  # 非空字符串才执行
                os.makedirs(dir_name, exist_ok=True)

            # 获取文件大小（用于进度条）
            head_response = self.s3_client.head_object(
                Bucket=bucket_name,
                Key=object_name
            )
            file_size = head_response.get('ContentLength', 0)

            # 下载文件（带进度条）
            with tqdm(total=file_size, unit='B', unit_scale=True, desc=f"下载 {object_name}") as pbar:
                def download_progress(chunk):
                    pbar.update(chunk)

                self.s3_client.download_file(
                    Bucket=bucket_name,
                    Key=object_name,
                    Filename=save_path,
                    Callback=download_progress
                )

            # 验证文件大小
            downloaded_size = os.path.getsize(save_path)

            logger.info(f"⬇️ 文件下载成功: {save_path} ({downloaded_size} bytes)")

            return {
                'success': True,
                'bucket': bucket_name,
                'object_name': object_name,
                'save_path': save_path,
                'file_size': downloaded_size,
                'content_type': head_response.get('ContentType'),
                'metadata': head_response.get('Metadata', {}),
                'etag': head_response.get('ETag', '')
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                logger.error(f"对象不存在: {object_name}")
                return {'success': False, 'error': 'Object not found'}
            else:
                raise
        except Exception as e:
            logger.error(f"文件下载失败: {e}")
            return {'success': False, 'error': str(e)}

    @handle_s3_errors
    def download_to_memory(self, bucket_name: str, object_name: str) -> Dict:
        """
        下载文件到内存

        Args:
            bucket_name: 桶名称
            object_name: 对象名称

        Returns:
            下载结果（包含数据）
        """
        try:
            # 创建内存缓冲区
            data_stream = io.BytesIO()

            # 下载到内存
            self.s3_client.download_fileobj(
                Bucket=bucket_name,
                Key=object_name,
                Fileobj=data_stream
            )

            # 获取数据
            data = data_stream.getvalue()
            data_size = len(data)

            # 获取元数据
            head_response = self.s3_client.head_object(
                Bucket=bucket_name,
                Key=object_name
            )

            logger.info(f"⬇️ 文件下载到内存: {object_name} ({data_size} bytes)")

            return {
                'success': True,
                'bucket': bucket_name,
                'object_name': object_name,
                'data': data,
                'data_size': data_size,
                'content_type': head_response.get('ContentType'),
                'metadata': head_response.get('Metadata', {}),
                'etag': head_response.get('ETag', '')
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                return {'success': False, 'error': 'Object not found'}
            else:
                raise

    @handle_s3_errors
    def list_objects(self, bucket_name: str, prefix: str = '', max_keys: int = 1000) -> List[Dict]:
        """
        列出桶内对象

        Args:
            bucket_name: 桶名称
            prefix: 前缀过滤
            max_keys: 最大返回数量

        Returns:
            对象列表
        """
        try:
            objects = []

            # 使用分页器获取所有对象
            paginator = self.s3_client.get_paginator('list_objects_v2')
            page_iterator = paginator.paginate(
                Bucket=bucket_name,
                Prefix=prefix,
                PaginationConfig={'MaxItems': max_keys}
            )

            for page in page_iterator:
                if 'Contents' in page:
                    for obj in page['Contents']:
                        objects.append({
                            'key': obj['Key'],
                            'size': obj['Size'],
                            'last_modified': obj['LastModified'],
                            'etag': obj['ETag'].strip('"'),
                            'storage_class': obj.get('StorageClass', 'STANDARD'),
                            'url': self.get_file_url(bucket_name, obj['Key'])
                        })

            logger.info(f"列出桶 '{bucket_name}' 中的 {len(objects)} 个对象")
            return objects

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchBucket':
                logger.error(f"桶不存在: {bucket_name}")
                return []
            else:
                raise

    @handle_s3_errors
    def get_object_info(self, bucket_name: str, object_name: str) -> Dict:
        """
        获取对象信息

        Args:
            bucket_name: 桶名称
            object_name: 对象名称

        Returns:
            对象信息
        """
        try:
            response = self.s3_client.head_object(
                Bucket=bucket_name,
                Key=object_name
            )

            return {
                'success': True,
                'bucket': bucket_name,
                'object_name': object_name,
                'content_type': response.get('ContentType'),
                'content_length': response.get('ContentLength'),
                'last_modified': response.get('LastModified'),
                'etag': response.get('ETag', '').strip('"'),
                'metadata': response.get('Metadata', {}),
                'storage_class': response.get('StorageClass', 'STANDARD'),
                'url': self.get_file_url(bucket_name, object_name)
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                return {'success': False, 'error': 'Object not found'}
            else:
                raise

    @handle_s3_errors
    def delete_object(self, bucket_name: str, object_name: str) -> Dict:
        """
        删除对象

        Args:
            bucket_name: 桶名称
            object_name: 对象名称

        Returns:
            删除结果
        """
        try:
            self.s3_client.delete_object(
                Bucket=bucket_name,
                Key=object_name
            )

            logger.info(f"🗑️ 对象删除成功: {bucket_name}/{object_name}")
            return {'success': True, 'bucket': bucket_name, 'object_name': object_name}

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                logger.warning(f"对象不存在: {object_name}")
                return {'success': False, 'error': 'Object not found'}
            else:
                raise

    @handle_s3_errors
    def copy_object(self,
                    source_bucket: str,
                    source_key: str,
                    dest_bucket: str,
                    dest_key: str = None) -> Dict:
        """
        复制对象

        Args:
            source_bucket: 源桶名称
            source_key: 源对象名称
            dest_bucket: 目标桶名称
            dest_key: 目标对象名称（默认为源对象名）

        Returns:
            复制结果
        """
        try:
            if dest_key is None:
                dest_key = source_key

            # 构建复制源
            copy_source = {
                'Bucket': source_bucket,
                'Key': source_key
            }

            # 执行复制
            self.s3_client.copy_object(
                CopySource=copy_source,
                Bucket=dest_bucket,
                Key=dest_key
            )

            logger.info(f"📋 对象复制成功: {source_bucket}/{source_key} -> {dest_bucket}/{dest_key}")

            return {
                'success': True,
                'source': f"{source_bucket}/{source_key}",
                'destination': f"{dest_bucket}/{dest_key}",
                'destination_url': self.get_file_url(dest_bucket, dest_key)
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                logger.error(f"源对象不存在: {source_bucket}/{source_key}")
                return {'success': False, 'error': 'Source object not found'}
            else:
                raise

    def get_file_url(self, bucket_name: str, object_name: str) -> str:
        """
        获取文件的访问 URL

        Args:
            bucket_name: 桶名称
            object_name: 对象名称

        Returns:
            文件访问 URL
        """
        # RustFS 的 URL 格式通常是: http://endpoint/bucket/object
        return f"{self.endpoint}/{bucket_name}/{object_name}"

    '''
        预签名 URL 方案: 在不暴露永久密钥的情况下, 让别人可以通过http进行访问
    '''
    def get_presigned_url(self,
                          bucket_name: str,
                          object_name: str,
                          expiration: int = 3600,
                          method: str = 'get_object') -> Dict:
        """
        获取预签名 URL（用于临时访问）

        Args:
            bucket_name: 桶名称
            object_name: 对象名称
            expiration: 过期时间（秒）
            method: 访问方法（get_object/put_object）

        Returns:
            预签名 URL
        """
        try:
            if method == 'get_object':
                url = self.s3_client.generate_presigned_url(
                    'get_object',
                    Params={'Bucket': bucket_name, 'Key': object_name},
                    ExpiresIn=expiration
                )
            elif method == 'put_object':
                url = self.s3_client.generate_presigned_url(
                    'put_object',
                    Params={'Bucket': bucket_name, 'Key': object_name},
                    ExpiresIn=expiration
                )
            else:
                raise ValueError(f"不支持的 method: {method}")

            return {
                'success': True,
                'url': url,
                'bucket': bucket_name,
                'object_name': object_name,
                'expiration_seconds': expiration,
                'method': method
            }

        except Exception as e:
            logger.error(f"生成预签名 URL 失败: {e}")
            return {'success': False, 'error': str(e)}

    def _calculate_file_hash(self, file_path: str, algorithm: str = 'md5') -> str:
        """
        计算文件哈希值

        Args:
            file_path: 文件路径
            algorithm: 哈希算法（md5/sha256）

        Returns:
            哈希值
        """
        hash_func = hashlib.md5() if algorithm == 'md5' else hashlib.sha256()

        with open(file_path, 'rb') as f:
            # 分块读取大文件
            for chunk in iter(lambda: f.read(4096), b''):
                hash_func.update(chunk)

        return hash_func.hexdigest()

    def get_bucket_policy(self, bucket_name: str) -> Dict:
        """
        获取桶策略

        Args:
            bucket_name: 桶名称

        Returns:
            桶策略
        """
        try:
            response = self.s3_client.get_bucket_policy(Bucket=bucket_name)
            policy = json.loads(response['Policy'])

            return {
                'success': True,
                'bucket': bucket_name,
                'policy': policy,
                'policy_text': response['Policy']
            }

        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchBucketPolicy':
                return {'success': False, 'error': 'No bucket policy'}
            else:
                raise

    def set_bucket_policy(self, bucket_name: str, policy: Dict) -> Dict:
        """
        设置桶策略

        Args:
            bucket_name: 桶名称
            policy: 策略字典

        Returns:
            设置结果
        """
        try:
            policy_json = json.dumps(policy)

            self.s3_client.put_bucket_policy(
                Bucket=bucket_name,
                Policy=policy_json
            )

            logger.info(f"✅ 桶策略设置成功: {bucket_name}")
            return {'success': True, 'bucket': bucket_name}

        except Exception as e:
            logger.error(f"设置桶策略失败: {e}")
            return {'success': False, 'error': str(e)}


class RustFSManager:
    """RustFS 管理工具类"""

    def __init__(self, client: RustFSClient):
        self.client = client

    def create_bucket_with_retention(self,
                                     bucket_name: str,
                                     retention_days: int = 30) -> Dict:
        """
        创建带保留策略的桶

        Args:
            bucket_name: 桶名称
            retention_days: 保留天数

        Returns:
            创建结果
        """
        # 创建桶
        result = self.client.create_bucket(bucket_name)

        if not result['success']:
            return result

        # 设置生命周期策略
        lifecycle_policy = {
            'Rules': [
                {
                    'ID': 'ExpirationRule',
                    'Status': 'Enabled',
                    'Prefix': '',
                    'Expiration': {
                        'Days': retention_days
                    }
                }
            ]
        }

        try:
            self.client.s3_client.put_bucket_lifecycle_configuration(
                Bucket=bucket_name,
                LifecycleConfiguration=lifecycle_policy
            )

            logger.info(f"✅ 创建带保留策略的桶: {bucket_name} ({retention_days}天)")

            result['retention_days'] = retention_days
            return result

        except Exception as e:
            logger.error(f"设置生命周期策略失败: {e}")
            # 回滚：删除桶
            self.client.delete_bucket(bucket_name, force=True)
            return {'success': False, 'error': f'Failed to set lifecycle: {str(e)}'}

    def sync_directory(self,
                       local_dir: str,
                       bucket_name: str,
                       prefix: str = '',
                       overwrite: bool = False) -> Dict:
        """
        同步本地目录到 RustFS

        Args:
            local_dir: 本地目录
            bucket_name: 桶名称
            prefix: 对象前缀
            overwrite: 是否覆盖已存在文件

        Returns:
            同步结果
        """
        if not os.path.exists(local_dir):
            return {'success': False, 'error': f'Local directory not found: {local_dir}'}

        if not os.path.isdir(local_dir):
            return {'success': False, 'error': f'Not a directory: {local_dir}'}

        # 获取本地文件列表
        local_files = []
        for root, dirs, files in os.walk(local_dir):
            for file in files:
                local_path = os.path.join(root, file)
                # 计算相对路径
                rel_path = os.path.relpath(local_path, local_dir)
                # 添加前缀
                object_name = os.path.join(prefix, rel_path).replace('\\', '/')
                local_files.append({
                    'local_path': local_path,
                    'object_name': object_name,
                    'size': os.path.getsize(local_path)
                })

        # 上传文件
        results = []
        success_count = 0
        fail_count = 0

        for file_info in tqdm(local_files, desc="同步文件"):
            # 检查是否已存在
            if not overwrite:
                try:
                    self.client.s3_client.head_object(
                        Bucket=bucket_name,
                        Key=file_info['object_name']
                    )
                    # 文件已存在，跳过
                    results.append({
                        'object_name': file_info['object_name'],
                        'status': 'skipped',
                        'reason': 'already exists'
                    })
                    continue
                except:
                    pass

            # 上传文件
            result = self.client.upload_file(
                bucket_name=bucket_name,
                file_path=file_info['local_path'],
                object_name=file_info['object_name']
            )

            if result['success']:
                success_count += 1
                results.append({
                    'object_name': file_info['object_name'],
                    'status': 'uploaded',
                    'file_size': file_info['size']
                })
            else:
                fail_count += 1
                results.append({
                    'object_name': file_info['object_name'],
                    'status': 'failed',
                    'error': result.get('error', 'unknown error')
                })

        return {
            'success': fail_count == 0,
            'total_files': len(local_files),
            'success_count': success_count,
            'fail_count': fail_count,
            'results': results
        }


# 使用示例
def main():
    """使用示例"""

    # 1. 创建客户端
    client = RustFSClient(
        endpoint="http://localhost:9000",
        access_key="rustfsadmin",
        secret_key="rustfsadmin",
        region="us-east-1"
    )

    # 2. 检查连接
    if not client.check_connection():
        print("❌ 无法连接到 RustFS")
        return

    # 3. 创建桶
    bucket_name = "my-test-bucket"
    create_result = client.create_bucket(bucket_name)

    if not create_result['success']:
        print(f"❌ 创建桶失败: {create_result.get('error')}")
        return

    print(f"✅ 桶创建成功: {bucket_name}")

    # 4. 上传文件
    test_file = "./test3.md"
    if not os.path.exists(test_file):
        # 创建测试文件
        with open(test_file, 'w') as f:
            f.write("Hello RustFS! This is a test file.")

    upload_result = client.upload_file(
        bucket_name=bucket_name,
        file_path=test_file,
        object_name="documents/test.txt"
    )

    if upload_result['success']:
        print(f"✅ 文件上传成功:")
        print(f"   文件ID: {upload_result['object_name']}")
        print(f"   文件大小: {upload_result['file_size']} bytes")
        print(f"   访问URL: {upload_result['file_url']}")

    # 5. 列出桶内对象
    objects = client.list_objects(bucket_name)
    print(f"\n📁 桶 '{bucket_name}' 中的对象:")
    for obj in objects:
        print(f"  - {obj['key']} ({obj['size']} bytes)")

    # 6. 下载文件
    download_result = client.download_file(
        bucket_name=bucket_name,
        object_name="documents/test.txt",
        save_path="downloaded_test.txt"
    )

    if download_result['success']:
        print(f"\n⬇️ 文件下载成功: {download_result['save_path']}")

    # 7. 获取文件信息
    info_result = client.get_object_info(
        bucket_name=bucket_name,
        object_name="documents/test.txt"
    )

    if info_result['success']:
        print(f"\n📄 文件信息:")
        print(f"   内容类型: {info_result['content_type']}")
        print(f"   文件大小: {info_result['content_length']} bytes")
        print(f"   最后修改: {info_result['last_modified']}")

    # 8. 获取预签名 URL（1小时内有效）
    presigned_result = client.get_presigned_url(
        bucket_name=bucket_name,
        object_name="documents/test.txt",
        expiration=3600
    )

    if presigned_result['success']:
        print(f"\n🔗 预签名 URL (1小时有效):")
        print(f"   {presigned_result['url']}")

