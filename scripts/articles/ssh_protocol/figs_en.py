"""Make figs/en/*.html from figs/ru/*.html by replacing the Russian labels.
keys.html is written separately (its layout was made for both languages).
Run: python3 scripts/articles/ssh_protocol/figs_en.py"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
EN = {
    "Зашифрованный SSH-туннель": "Encrypted SSH tunnel",
    "Клиент": "Client",
    "Сервер": "Server",
    "Один SSH-транспорт может обслуживать несколько логических каналов.": "One SSH transport can carry several logical channels.",
    "Мультиплексирование каналов SSH": "SSH channel multiplexing",
    "Интерактивный пример Diffie–Hellman": "Interactive Diffie–Hellman example",
    "Секрет клиента a: ": "Client secret a: ",
    "Секрет сервера b: ": "Server secret b: ",
    "Секрет a": "Secret a",
    "Секрет b": "Secret b",
    "Общий секрет ": "Shared secret ",
    "Сбросить пример": "Reset example",
    "Для изменения параметров включите JavaScript. Статический пример остаётся доступен.": "Enable JavaScript to change the parameters. The static example remains available.",
    "Изменяйте a и b: обе стороны вычисляют одинаковый секрет. Малые числа не обеспечивают реальной безопасности.": "Change a and b: both sides compute the same secret. Small numbers give no real security.",
    "Обмен публичными значениями A и B": "Exchange of the public values A and B",
    "SSH-клиент": "SSH client",
    "SSH-сервер": "SSH server",
    "ЗАЩИЩЁННЫЙ КАНАЛ": "SECURE CHANNEL",
    "1. TCP-соединение": "1. TCP connection",
    "Обычно порт 22": "Usually port 22",
    "2. Версии и алгоритмы": "2. Versions and algorithms",
    "3. Обмен ключами": "3. Key exchange",
    "Общий секрет K": "Shared secret K",
    "4. Подлинность сервера": "4. Server authenticity",
    "Host key + подпись": "Host key + signature",
    "5. Активация шифрования": "5. Encryption switched on",
    "6. Аутентификация клиента": "6. Client authentication",
    "User key + подпись": "User key + signature",
    "7. Открытие канала": "7. Channel opened",
    "Схема SSH handshake; шаги 3–4 составляют единый криптографический обмен. Ответы на запросы аутентификации показаны в отдельной схеме ниже.":
        "The SSH handshake; steps 3–4 form a single cryptographic exchange. The replies to authentication requests are shown in a separate diagram below.",
    "Последовательность сообщений": "Message sequence",
    "Классическая криптография": "Classical cryptography",
    "Постквантовая криптография": "Post-quantum cryptography",
    "Сеансовые ключи SSH": "SSH session keys",
    "Два независимых секрета объединяются; итоговый секрет используется стандартным механизмом SSH KDF.":
        "Two independent secrets are combined; the result goes into the standard SSH key derivation.",
    "Гибридный обмен ML-KEM и X25519": "Hybrid ML-KEM and X25519 key exchange",
    "Клиент → сервер": "Client → server",
    "Сервер → клиент": "Server → client",
    "Для AEAD отдельный HMAC-ключ не требуется. Набор параметров зависит от шифра.": "AEAD ciphers need no separate HMAC key. The set of parameters depends on the cipher.",
    "Вывод отдельных сеансовых ключей для двух направлений": "Deriving separate session keys for the two directions",
    "получает pk": "receives pk",
    "публичный ключ (ML-KEM-768: 1184 байт)": "public key (ML-KEM-768: 1184 bytes)",
    "шифротекст (1088 байт)": "ciphertext (1088 bytes)",
    "KEM: сервер «упаковывает» случайный секрет K публичным ключом клиента; распаковать его может только владелец sk.":
        "KEM: the server “wraps” a random secret K with the client's public key; only the holder of sk can unwrap it.",
    "Механизм инкапсуляции ключа (KEM)": "Key encapsulation mechanism (KEM)",
    "Посредник": "Attacker",
    "Расшифровка и повторное шифрование": "Decrypts and re-encrypts",
    "Стороны не знают о посреднике": "Neither side knows about the attacker",
    "Шифрование без проверки подлинности не гарантирует безопасность.": "Encryption without authentication does not guarantee security.",
    "Атака man-in-the-middle": "Man-in-the-middle attack",
    "y — переход на PQC": "y — migration to PQC",
    "x — срок секретности": "x — secrecy lifetime",
    "z — до появления CRQC": "z — time until a CRQC",
    "раскрыто": "exposed",
    "x + y &gt; z: данные, отправленные": "x + y &gt; z: data sent today",
    "сегодня, будут раскрыты до срока": "is exposed before it expires",
    "сегодня": "today",
    "время": "time",
    "Неравенство Моски: если переход и срок секретности вместе длиннее, чем время до появления квантового компьютера, данные уже сейчас под угрозой.":
        "Mosca's inequality: if migration time plus secrecy lifetime exceeds the time until a quantum computer arrives, data is already at risk today.",
    "Неравенство Моски": "Mosca's inequality",
    "Размер подписи, байт": "Signature size, bytes",
    "Синие — классические подписи, фиолетовые — постквантовые. Масштаб линейный: подпись Ed25519 почти не видна рядом с SLH-DSA.":
        "Blue: classical signatures; purple: post-quantum. Linear scale: an Ed25519 signature is barely visible next to SLH-DSA.",
    "Сравнение размеров подписей": "Signature sizes compared",
    "Номинальный размер ключа": "Nominal key size",
    "3072 бит": "3072 bits",
    "256 бит": "256 bits",
    "Все три варианта обеспечивают приблизительно 128 бит классической стойкости. Показаны номинальные размеры, не размеры файлов.":
        "All three give roughly 128 bits of classical security. Nominal sizes are shown, not file sizes.",
    "Сравнение размеров ключей при стойкости около 128 бит": "Key sizes at about 128-bit security",
    "TCP three-way handshake. На данном этапе криптографической защиты нет.": "TCP three-way handshake. There is no cryptographic protection at this stage.",
    "Session ID + запрос": "Session ID + request",
    "Ключ разрешён?": "Key allowed?",
    "Подпись корректна?": "Signature valid?",
    "Доступ разрешён": "Access granted",
    "Приватный ключ не передаётся по сети. Необязательный предварительный запрос допустимости ключа опущен.":
        "The private key never crosses the network. The optional preliminary query (is this key acceptable?) is omitted.",
    "Аутентификация пользователя с цифровой подписью": "User authentication with a digital signature",
}
# Longest first, so "Общий секрет K" wins over "Общий секрет ", "сегодня, ..." over "сегодня".
KEYS = sorted(EN, key=len, reverse=True)
CYR = re.compile(r"[А-Яа-яЁё]")

for src in sorted((HERE / "figs" / "ru").glob("*.html")):
    if src.name == "keys.html":
        continue
    t = src.read_text(encoding="utf-8")
    for k in KEYS:
        t = t.replace(f">{k}<", f">{EN[k]}<").replace(f'"{k}"', f'"{EN[k]}"')
    left = CYR.findall(t)
    assert not left, (src.name, re.findall(r">[^<]*[А-Яа-яЁё][^<]*<", t))
    (HERE / "figs" / "en" / src.name).write_text(t, encoding="utf-8")
print("ok")
