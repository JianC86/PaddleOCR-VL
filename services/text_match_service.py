# 开发人员：SRX
# 功能：AC自动机敏感词检测（数据库读取敏感词 + JSON读取文本 + 过滤image）
import psycopg2
import json
import os
from psycopg2.extras import DictCursor
from collections import deque


class ACSensitiveWordDetector:
    """AC自动机实现多模式串匹配（优化初始化逻辑，解决命中问题）"""

    class _Node:
        __slots__ = ['children', 'fail', 'is_end', 'word']

        def __init__(self):
            self.children = dict()
            self.fail = None
            self.is_end = False
            self.word = None

    def __init__(self):
        """构造函数：创建对象时自动完成所有初始化流程"""
        self.root = self._Node()
        self.is_initialized = False  # 标记是否已初始化，避免重复构建

        # 步骤1：从数据库加载敏感词
        self.sensitive_words = self.load_sensitive_words_from_db()

        # 步骤2：校验敏感词，无则终止
        if not self.sensitive_words:
            print("⚠️  无可用敏感词，AC自动机初始化失败")
            self.is_initialized = False
            return

        # 步骤3：自动初始化AC自动机（构建字典树+失配指针）
        self.initialize()

    def preprocess_words(self, sensitive_words):
        """敏感词预处理：去重、过滤空值、排序"""
        if not sensitive_words:
            return []
        # 去重+过滤空值+去除首尾空格
        processed_words = list({word.strip() for word in sensitive_words if word and word.strip()})
        # 按长度升序、字符升序排序（短词优先匹配）
        processed_words.sort(key=lambda x: (len(x), x))
        return processed_words

    def build_trie_tree(self, sensitive_words):
        """构建字典树"""
        for word in sensitive_words:
            current_node = self.root
            for char in word:
                if char not in current_node.children:
                    current_node.children[char] = self._Node()
                current_node = current_node.children[char]
            current_node.is_end = True
            current_node.word = word

    def build_fail_pointer(self):
        """生成失配指针"""
        queue = deque()
        # 根节点子节点失配指针指向根
        for child_node in self.root.children.values():
            child_node.fail = self.root
            queue.append(child_node)

        while queue:
            current_node = queue.popleft()
            for char, child_node in current_node.children.items():
                fail_node = current_node.fail
                # 回溯失配指针，直到找到匹配或根节点
                while fail_node and char not in fail_node.children:
                    fail_node = fail_node.fail
                child_node.fail = fail_node.children[char] if (fail_node and char in fail_node.children) else self.root
                queue.append(child_node)

    def initialize(self):
        """统一初始化：预处理词库+构建字典树+失配指针（仅执行一次）"""
        if self.is_initialized:
            return
        # 预处理敏感词
        processed_words = self.preprocess_words(self.sensitive_words)
        # 构建字典树
        self.build_trie_tree(processed_words)
        # 构建失配指针
        self.build_fail_pointer()
        self.is_initialized = True
        print(f"✅ AC自动机初始化完成，敏感词库数量：{len(processed_words)}")

    def match_sensitive_words(self, text):
        """核心匹配逻辑（优化回溯效率）"""
        if not text or not self.is_initialized:
            return set()

        current_node = self.root
        hit_words = set()

        for char in text:
            # 失配回溯：直到找到匹配或根节点
            while current_node != self.root and char not in current_node.children:
                current_node = current_node.fail

            # 找到匹配字符，移动到子节点；否则留在根节点
            current_node = current_node.children[char] if char in current_node.children else self.root

            # 收集所有命中的敏感词
            temp_node = current_node
            while temp_node != self.root:
                if temp_node.is_end and temp_node.word:
                    hit_words.add(temp_node.word)
                temp_node = temp_node.fail

        return hit_words

    def detect(self, text):
        """简化检测接口：仅传入文本（初始化已完成）"""
        hit_words = self.match_sensitive_words(text)
        return {
            "is_sensitive": len(hit_words) > 0,
            "hit_words": list(hit_words),
            "hit_count": len(hit_words)
        }

    def load_sensitive_words_from_db(self):
        """读取数据库中的文本类敏感词（实例方法）"""
        # 数据库配置（请替换为你的实际配置）
        PG_CONFIG = {
            "host": "localhost",
            "port": 5432,
            "user": "postgres",
            "password": "864479373",
            "database": "sensitive_match"
        }

        sensitive_words = []
        try:
            conn = psycopg2.connect(**PG_CONFIG)
            cursor = conn.cursor(cursor_factory=DictCursor)
            # 查询所有文本类敏感词（包括禁用状态，避免漏查）
            sql = """
                SELECT sensitive_word 
                FROM public.system_sensitive_master 
                WHERE media_type = 'text'
            """
            cursor.execute(sql)

            results = cursor.fetchall()
            sensitive_words = [row['sensitive_word'] for row in results if row['sensitive_word']]

            cursor.close()
            conn.close()

            # 打印敏感词库验证信息
            print(f"✅ 从数据库读取敏感词 {len(sensitive_words)} 个，前10个：{sensitive_words[:10]}")
        except Exception as e:
            print(f"❌ 读取数据库敏感词失败：{e}")

        return sensitive_words


def load_text_from_json(json_file_path):
    """读取JSON中除image外的所有非空block_content"""
    if not os.path.exists(json_file_path):
        print(f"❌ JSON文件不存在：{json_file_path}")
        return ""

    all_text_content = []
    try:
        with open(json_file_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)

        parsing_res_list = json_data.get("parsing_res_list", [])
        if not isinstance(parsing_res_list, list):
            print(f"⚠️ parsing_res_list不是列表类型，跳过")
            return ""

        # 遍历并过滤image类型，收集非空内容
        for block in parsing_res_list:
            if not isinstance(block, dict):
                continue

            block_label = block.get("block_label")
            block_content = block.get("block_content", "").strip()

            if block_label == "image":
                continue
            if block_content:
                all_text_content.append(block_content)

        final_text = "\n".join(all_text_content)
        # 打印读取的文本验证信息
        print(f"\n📝 读取到的待检测文本：")
        print(final_text)

        return final_text
    except json.JSONDecodeError:
        print(f"❌ JSON文件解析失败：格式错误")
    except Exception as e:
        print(f"❌ 读取JSON文件失败：{e}")

    return ""