from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class Settings:
    data_mode: str = "demo"
    database_url: str = ""
    demo_path: Path = Path(__file__).resolve().parents[2] / "data" / "demo.json"
    allowed_origins: tuple[str, ...] = ("http://localhost:3000", "http://localhost:8080")
    tile_base_url: str = "/tiles"

    @classmethod
    def from_env(cls):
        mode = os.getenv("DATA_MODE", "demo").lower()
        if mode not in {"demo", "postgres"}:
            raise ValueError("DATA_MODE must be demo or postgres")
        if mode == "postgres" and not os.getenv("DATABASE_URL"):
            raise ValueError("DATABASE_URL is required for DATA_MODE=postgres")
        default_path = Path(__file__).resolve().parents[2] / "data" / "demo.json"
        return cls(
            data_mode=mode,
            database_url=os.getenv("DATABASE_URL", ""),
            demo_path=Path(os.getenv("DEMO_DATA_PATH", str(default_path))),
            allowed_origins=tuple(x.strip() for x in os.getenv(
                "ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8080"
            ).split(",") if x.strip()),
            tile_base_url=os.getenv("TILE_BASE_URL", "/tiles").rstrip("/"),
        )
