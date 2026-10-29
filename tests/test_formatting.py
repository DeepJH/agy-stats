import unittest
from agy_stats.cli import char_width, str_width, truncate_to_width, pad_to_width, box_line, BOX_WIDTH


class TestFormattingUtils(unittest.TestCase):
    def test_char_width_ascii(self):
        self.assertEqual(char_width("a"), 1)
        self.assertEqual(char_width("1"), 1)
        self.assertEqual(char_width(" "), 1)
        self.assertEqual(char_width("\n"), 0)

    def test_char_width_east_asian(self):
        self.assertEqual(char_width("中"), 2)
        self.assertEqual(char_width("文"), 2)
        self.assertEqual(char_width("！"), 2)

    def test_char_width_emoji(self):
        self.assertEqual(char_width("🚀"), 2)
        self.assertEqual(char_width("📊"), 2)
        self.assertEqual(char_width("⚡"), 2)

    def test_str_width(self):
        # 英文: 5
        self.assertEqual(str_width("hello"), 5)
        # 中文: 2*2 = 4
        self.assertEqual(str_width("测试"), 4)
        # 混合: 2 + 1 + 2 + 4 = 9
        self.assertEqual(str_width("🚀 A 中文"), 9)

    def test_truncate_to_width(self):
        s = "这是一个很长的测试标题文本"
        truncated = truncate_to_width(s, 10, suffix="..")
        self.assertTrue(str_width(truncated) <= 10)
        self.assertTrue(truncated.endswith(".."))

    def test_pad_to_width(self):
        self.assertEqual(str_width(pad_to_width("test", 10, align="left")), 10)
        self.assertEqual(str_width(pad_to_width("测试", 10, align="right")), 10)
        self.assertEqual(str_width(pad_to_width("🚀", 10, align="center")), 10)

    def test_box_line(self):
        line = box_line("  测试内容", inner_w=BOX_WIDTH)
        self.assertTrue(line.startswith("│"))
        self.assertTrue(line.endswith("│"))
        # 整体视觉宽度应当正好等于 inner_w + 2 (左右边框各宽 1)
        self.assertEqual(str_width(line), BOX_WIDTH + 2)


if __name__ == "__main__":
    unittest.main()
