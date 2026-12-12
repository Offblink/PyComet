"""AES 辅助：密钥从口令 sha256 派生，CBC + 随机 IV。"""

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
import base64
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
from Crypto.Random import get_random_bytes


class AESHelper:
    """AES加密辅助类"""
    def __init__(self, key):
        from hashlib import sha256
        self.key = sha256(key.encode('utf-8')).digest()
    
    def encrypt(self, plaintext):
        iv = get_random_bytes(AES.block_size)
        cipher = AES.new(self.key, AES.MODE_CBC, iv)
        ciphertext = cipher.encrypt(pad(plaintext.encode('utf-8'), AES.block_size))
        return base64.b64encode(iv + ciphertext).decode('utf-8')
    
    def decrypt(self, encrypted_text):
        try:
            data = base64.b64decode(encrypted_text)
            iv = data[:AES.block_size]
            ciphertext = data[AES.block_size:]
            cipher = AES.new(self.key, AES.MODE_CBC, iv)
            plaintext = unpad(cipher.decrypt(ciphertext), AES.block_size)
            return plaintext.decode('utf-8')
        except Exception as e:
            print(f"解密失败: {e}")
            return ""
