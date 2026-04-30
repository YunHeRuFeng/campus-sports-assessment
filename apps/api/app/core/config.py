from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Campus Sports Assessment API"
    api_prefix: str = "/api/v1"
    demo_teacher_id: str = "00000000-0000-0000-0000-000000000001"
    demo_teacher_username: str = "teacher"
    max_video_size_mb: int = 500

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parents[4]

    @property
    def storage_dir(self) -> Path:
        return self.project_root / "storage"

    @property
    def videos_dir(self) -> Path:
        return self.storage_dir / "videos"

    @property
    def annotated_dir(self) -> Path:
        return self.storage_dir / "annotated"

    @property
    def keypoints_dir(self) -> Path:
        return self.storage_dir / "keypoints"

    @property
    def database_path(self) -> Path:
        return self.storage_dir / "campus_sports.sqlite3"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"

    @property
    def max_video_size_bytes(self) -> int:
        return self.max_video_size_mb * 1024 * 1024

    def ensure_storage_dirs(self) -> None:
        for path in (
            self.storage_dir,
            self.videos_dir,
            self.annotated_dir,
            self.keypoints_dir,
            self.storage_dir / "reports",
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
