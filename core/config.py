import logging
import hashlib
import secrets
import re
from pathlib import Path
from typing import Literal, Annotated
from pydantic import StringConstraints, BaseModel, ConfigDict, Field, PositiveInt, NonNegativeInt, field_validator
from core.utils import ROOT, save_json

FILE = ROOT / 'config/config.json'


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False, str_strip_whitespace=True, str_min_length=1)


class Event(Model):
    name: str = Field(pattern=r'^[\p{L}\p{N}_ -]+$', max_length=100)

    @field_validator('name')
    @classmethod
    def safe(cls, v):
        if Path(v).is_reserved():
            raise ValueError('Reserved device name')
        return v


class UI(Model):
    theme: Literal['retro_theme']
    fullscreen: bool
    icon_path: str


class Idle(Model):
    enabled: bool
    timeout_seconds: PositiveInt
    video_path: str
    loop: bool
    volume: float = Field(ge=0, le=1)


class Camera(Model):
    type: Literal['webcam', 'canon', 'fujifilm']
    device_index: NonNegativeInt
    capture_timeout_seconds: PositiveInt


class Capture(Model):
    countdown_seconds: int = Field(ge=1, le=60)
    touch_enabled: bool
    remote_enabled: bool
    keyboard_key: str
    retake_enabled: bool
    retake_mode: Literal['full_session']


class Template(Model):
    directory: str
    alpha_threshold: int = Field(ge=1, le=255)
    min_slot_area_ratio: float = Field(gt=0, lt=1)
    row_tolerance_ratio: float = Field(ge=0, lt=1)


class Printing(Model):
    mode: Literal['mock','windows'] = 'windows' 
    printer_name: str
    paper_size: Literal['A5','A4']
    dpi: int = Field(ge=72, le=1200)
    copies: int = Field(ge=1, le=99)
    offset_x_mm: float = Field(ge=-50, le=50)
    offset_y_mm: float = Field(ge=-50, le=50)


class Session(Model):
    timeout_seconds: PositiveInt
    thank_you_seconds: PositiveInt


class Storage(Model):
    output_directory: str
    jpeg_quality: int = Field(ge=1, le=100)


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return 'scrypt$' + salt + '$' + digest.hex()


class Admin(Model):
    username: str
    password: Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=1024)] = Field(repr=False)

    @field_validator('password')
    @classmethod
    def validate_password(cls, value):
        if value.startswith('scrypt$'):
            if not re.fullmatch(r'scrypt[$][a-f0-9]{32}[$][a-f0-9]{128}',value):
                raise ValueError('Invalid admin hash')
            return value
        return password_hash(value)

    enabled: bool
    host: Literal['127.0.0.1','localhost']
    port: int = Field(ge=1, le=65535)


class License(Model):
    path: str


class Log(Model):
    path: str
    level: Literal['DEBUG','INFO','WARNING','ERROR','CRITICAL']


class Settings(Model):
    event: Event
    ui: UI
    idle: Idle
    camera: Camera
    capture: Capture
    template: Template
    printing: Printing
    session: Session
    storage: Storage
    admin: Admin
    license: License
    logging: Log

    def model_post_init(self, context):
        if self.storage.output_directory in ('.','') or self.template.directory in ('.',''):
            raise ValueError('Directory required')
        for value in (self.ui.icon_path, self.idle.video_path, self.template.directory,
                      self.storage.output_directory, self.license.path, self.logging.path):
            path = Path(value)
            if path.is_reserved() or path.anchor or '..' in path.parts or ':' in value or not (ROOT/path).resolve().is_relative_to(ROOT):
                raise ValueError('Unsafe path')
        if not self.capture.touch_enabled and not self.capture.remote_enabled:
            raise ValueError('No capture input')
        if self.session.timeout_seconds <= self.capture.countdown_seconds:
            raise ValueError('Session too short')
        if not self.logging.path.startswith('logs/') or not self.logging.path.endswith('.log'):
            raise ValueError('Invalid log path')
        if not self.license.path.startswith('license/') or not self.license.path.endswith('.key'):
            raise ValueError('Invalid license path')

    def public_config(self):
        return self.model_dump(exclude={'admin': {'password'}})

    def save(self, path=FILE):
        save_json(path, self.model_dump())


def load(path=FILE):
    try:
        import json
        raw = json.loads(path.read_bytes())
        cfg = Settings.model_validate(raw)
        if cfg.admin.password != raw['admin']['password']:
            cfg.save(path)
        return cfg
    except (OSError, ValueError):
        logging.error('Invalid or unreadable configuration')
        raise
