from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import Base, engine
from app.models.entities import ScoringRuleVersion, Sport, User


DEFAULT_SPORT_ID = "00000000-0000-0000-0000-000000000101"
DEFAULT_RULE_ID = "00000000-0000-0000-0000-000000000201"

DEFAULT_SPORTS = [
    {
        "id": DEFAULT_SPORT_ID,
        "rule_id": DEFAULT_RULE_ID,
        "code": "standing_long_jump",
        "name": "立定跳远",
        "description": "基于单目视频姿态分析的立定跳远动作规范评估",
        "rule_description": "MVP 立定跳远动作规范评分规则",
        "items": [
            {"code": "preparation_knee_flexion", "name": "起跳准备膝关节屈曲", "weight": 20, "metric": "min_knee_angle_before_takeoff"},
            {"code": "arm_swing_timing", "name": "摆臂与蹬伸时序", "weight": 20, "metric": "arm_peak_to_takeoff_delta_ms"},
            {"code": "landing_buffer", "name": "落地缓冲", "weight": 20, "metric": "landing_knee_angle"},
        ],
    },
    {
        "id": "00000000-0000-0000-0000-000000000102",
        "rule_id": "00000000-0000-0000-0000-000000000202",
        "code": "sit_up",
        "name": "1 分钟仰卧起坐",
        "description": "基于单目视频姿态分析的仰卧起坐动作计数、幅度与节奏评估",
        "rule_description": "MVP 仰卧起坐动作规范评分规则",
        "items": [
            {"code": "completion", "name": "完成数量", "weight": 25, "metric": "rep_rate_per_min"},
            {"code": "curl_range", "name": "卷腹幅度", "weight": 25, "metric": "trunk_curl_range"},
            {"code": "return_quality", "name": "还原质量", "weight": 20, "metric": "bottom_trunk_angle"},
            {"code": "body_stability", "name": "身体稳定", "weight": 15, "metric": "knee_angle_range"},
            {"code": "rhythm", "name": "动作节奏", "weight": 15, "metric": "rhythm_consistency"},
        ],
    },
    {
        "id": "00000000-0000-0000-0000-000000000103",
        "rule_id": "00000000-0000-0000-0000-000000000203",
        "code": "squat",
        "name": "深蹲/半蹲训练",
        "description": "基于单目视频姿态分析的深蹲与半蹲训练规范评估",
        "rule_description": "MVP 深蹲/半蹲动作规范评分规则",
        "items": [
            {"code": "depth_control", "name": "下蹲深度", "weight": 30, "metric": "min_knee_angle"},
            {"code": "trunk_stability", "name": "躯干稳定", "weight": 20, "metric": "trunk_forward_angle_bottom"},
            {"code": "knee_tracking", "name": "膝踝轨迹", "weight": 20, "metric": "knee_ankle_offset_bottom"},
            {"code": "rhythm", "name": "动作节奏", "weight": 15, "metric": "rhythm_consistency"},
            {"code": "finish_stability", "name": "复位稳定", "weight": 15, "metric": "hip_sway"},
        ],
    },
]


def init_db() -> None:
    settings.ensure_storage_dirs()
    Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        seed_defaults(db)


def seed_defaults(db: Session) -> None:
    user = db.get(User, settings.demo_teacher_id)
    if user is None:
        user = User(
            id=settings.demo_teacher_id,
            username=settings.demo_teacher_username,
            display_name="体育教师",
            password_hash="mvp-demo-password-hash",
            role="teacher",
        )
        db.add(user)

    for sport_config in DEFAULT_SPORTS:
        sport = db.query(Sport).filter(Sport.code == sport_config["code"]).first()
        if sport is None:
            sport = Sport(
                id=sport_config["id"],
                code=sport_config["code"],
                name=sport_config["name"],
                description=sport_config["description"],
                is_active=True,
            )
            db.add(sport)
            db.flush()
        else:
            sport.name = sport_config["name"]
            sport.description = sport_config["description"]
            sport.is_active = True

        rule = (
            db.query(ScoringRuleVersion)
            .filter(
                ScoringRuleVersion.sport_id == sport.id,
                ScoringRuleVersion.version == "v0.1",
            )
            .first()
        )
        if rule is None:
            rule = ScoringRuleVersion(
                id=sport_config["rule_id"],
                sport_id=sport.id,
                version="v0.1",
                config_json={"total_score": 100, "items": sport_config["items"]},
                description=sport_config["rule_description"],
                is_active=True,
            )
            db.add(rule)
        else:
            rule.config_json = {"total_score": 100, "items": sport_config["items"]}
            rule.description = sport_config["rule_description"]
            rule.is_active = True

    db.commit()
