import unittest

from pycomet.crypto import AESHelper


class TestAESHelper(unittest.TestCase):
    def setUp(self):
        self.helper = AESHelper("secret-passphrase")

    def test_round_trip_ascii(self):
        self.assertEqual(self.helper.decrypt(self.helper.encrypt("sk-abc123")), "sk-abc123")

    def test_round_trip_chinese(self):
        text = "接口密钥：测试"
        self.assertEqual(self.helper.decrypt(self.helper.encrypt(text)), text)

    def test_same_plaintext_gives_different_ciphertext(self):
        # 每次随机 IV，所以密文不同
        self.assertNotEqual(self.helper.encrypt("same"), self.helper.encrypt("same"))

    def test_wrong_key_returns_empty(self):
        other = AESHelper("another-passphrase")
        self.assertEqual(other.decrypt(self.helper.encrypt("payload")), "")

    def test_garbage_returns_empty(self):
        self.assertEqual(self.helper.decrypt("not-base64-@@@"), "")


if __name__ == "__main__":
    unittest.main()
