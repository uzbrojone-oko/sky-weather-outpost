from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SiteConfig(ConfigModel):
    id: str
    name: str
    type: str
    timezone: str


class NodeConfig(ConfigModel):
    id: str
    role: str
    name: str | None = None


class Rtl433Config(ConfigModel):
    enabled: bool
    mode: str
    replay_path: str | None = None


class Zigbee2MqttConfig(ConfigModel):
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = Field(default=1883, ge=1, le=65535)
    topic_prefix: str = "zigbee2mqtt"
    username: str | None = None
    password_env: str | None = None
    keepalive_seconds: int = Field(default=60, gt=0)
    qos: int = Field(default=0, ge=0, le=2)

    @model_validator(mode="after")
    def validate_auth(self) -> Zigbee2MqttConfig:
        if self.password_env and not self.username:
            raise ValueError("zigbee2mqtt.username is required when password_env is set")
        if not self.topic_prefix.strip("/"):
            raise ValueError("zigbee2mqtt.topic_prefix must not be empty")
        return self

    @property
    def normalized_topic_prefix(self) -> str:
        return self.topic_prefix.strip("/")


class TransitFavoriteConfig(ConfigModel):
    id: str
    name: str
    route_short_name: str
    stop_name: str
    direction: str
    stop_code: str | None = None
    leave_early_minutes: int = Field(default=12, ge=0, le=180)
    leave_reminder_window_minutes: int = Field(default=2, ge=1, le=30)
    leave_reminder_cutoff_minutes: int = Field(default=9, ge=0, le=180)
    leave_luck_window_minutes: int = Field(default=2, ge=1, le=30)

    @model_validator(mode="after")
    def validate_reminder_windows(self) -> TransitFavoriteConfig:
        if (
            self.leave_reminder_cutoff_minutes + self.leave_luck_window_minutes
            > self.leave_early_minutes
        ):
            raise ValueError(
                "leave_luck_window_minutes must fit between the cutoff and "
                "leave_early_minutes"
            )
        return self


class TransitConfig(ConfigModel):
    enabled: bool = False
    refresh_seconds: int = Field(default=20, ge=5, le=300)
    favorites: list[TransitFavoriteConfig] = Field(default_factory=list)


class SystemMetricsConfig(ConfigModel):
    enabled: bool
    interval_seconds: int = Field(gt=0)


class ModulesConfig(ConfigModel):
    rtl433: Rtl433Config
    system_metrics: SystemMetricsConfig
    zigbee2mqtt: Zigbee2MqttConfig = Field(default_factory=Zigbee2MqttConfig)
    transit: TransitConfig = Field(default_factory=TransitConfig)


class StorageConfig(ConfigModel):
    sqlite_path: str
    backup_max_age_days: int = Field(default=7, gt=0)
    min_free_disk_mb: int = Field(default=1024, gt=0)


class LoggingConfig(ConfigModel):
    level: str
    mode: str


class ApiConfig(ConfigModel):
    host: str
    port: int = Field(ge=1, le=65535)
    public_enabled: bool
    internal_enabled: bool


class DeviceMatchConfig(ConfigModel):
    source: str
    model: str | None = None
    id: int | str | None = None
    channel: int | None = None
    friendly_name: str | None = None

    @model_validator(mode="after")
    def validate_match_fields(self) -> DeviceMatchConfig:
        if self.source == "rtl433":
            if self.model is None or self.id is None or self.friendly_name is not None:
                raise ValueError("rtl433 matches require model and id fields")
        elif self.source == "zigbee2mqtt":
            if (
                not self.friendly_name
                or self.model is not None
                or self.id is not None
                or self.channel is not None
            ):
                raise ValueError("zigbee2mqtt matches require only friendly_name")
        elif self.model is None or self.id is None:
            raise ValueError(f"{self.source} matches require model and id fields")
        return self


class DeviceConfig(ConfigModel):
    key: str
    name: str
    type: str
    public: bool
    match: DeviceMatchConfig
    metrics: list[str]

    @model_validator(mode="after")
    def validate_key(self) -> DeviceConfig:
        if self.match.source == "zigbee2mqtt":
            expected_key = f"zigbee2mqtt:{self.match.friendly_name}"
            if self.key != expected_key:
                raise ValueError(
                    f"zigbee2mqtt device key must be {expected_key!r}"
                )
        return self


class DashboardConfig(ConfigModel):
    cards: list[str]
    home_enabled: bool = False


class OutpostConfig(ConfigModel):
    site: SiteConfig
    node: NodeConfig
    modules: ModulesConfig
    storage: StorageConfig
    logging: LoggingConfig
    api: ApiConfig
    devices: list[DeviceConfig]
    dashboard: DashboardConfig
