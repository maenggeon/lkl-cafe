import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_NAME = os.getenv("DB_NAME", "roastery")
    DB_USER = os.getenv("DB_USER", "roastery")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    # NL2SQL 용 읽기 전용 계정
    NL2SQL_DB_USER = os.getenv("NL2SQL_DB_USER", "nl2sql_ro")
    NL2SQL_DB_PASSWORD = os.getenv("NL2SQL_DB_PASSWORD", "")
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_BASE_URL = os.getenv('LLM_BASE_URL', 'https://api.openai.com/v1')
    LLM_MODEL = os.getenv('LLM_MODEL', 'gpt-4o-mini')
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
    MAX_CONTENT_LENGTH = 1024 * 1024
    # 브라우저의 프론트 출처를 명시적으로 허용한다.
    TRUSTED_ORIGINS = tuple(s.strip() for s in os.getenv(
        'TRUSTED_ORIGINS', 'http://localhost:8080,http://127.0.0.1:8080').split(',') if s.strip())

    JSON_SORT_KEYS = False
