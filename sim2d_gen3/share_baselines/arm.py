"""[Gen.3.7] 팔 식별자(명세 C9).

평가 조건 해시(``eval_condition_sha256``)는 소스 파일 내용을 포함해 소스 개정마다 바뀌고 공유 정책 옵션을 담지 않는다. 팔
식별자는 같은 조건의 서로 다른 공유 설정을 구별하기 위한 별도의 짧은 해시다:

    arm_id = SHA-256 앞 12자 of 정규 JSON(키 정렬, 구분자 "," ":", 공백 없음) of
    {"share", "share_options"(정규화), "protocol"(protocol_record), "representation", "queue", "direct", "info",
     "profile", "profile_hash", "source"}

``source``는 공유 정책과 전송·환경 소스(``ARM_SOURCE_FILES``)의 줄바꿈 정규화 내용 해시다.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[2]
ARM_SOURCE_FILES = ("sim2d_gen3/share.py", "sim2d_gen3/share_baselines/__init__.py",
                    "sim2d_gen3/share_baselines/common.py", "sim2d_gen3/share_baselines/delta_crdt.py",
                    "sim2d_gen3/share_baselines/no_map.py", "sim2d_gen3/share_baselines/marble.py",
                    "sim2d_gen3/share_baselines/mocha.py", "sim2d_gen3/share_baselines/shi.py",
                    "sim2d_gen3/transport.py", "sim2d_gen3/env.py")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def arm_source_sha256() -> str:
    h = hashlib.sha256()
    for rel in ARM_SOURCE_FILES:
        data = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
        h.update(rel.encode("ascii") + b"\0" + hashlib.sha256(data).hexdigest().encode("ascii") + b"\n")
    return h.hexdigest()


def arm_identity(*, share: str, share_options: Dict[str, Any], protocol_record: Dict[str, Any],
                 profile: str, profile_hash: Optional[str], info: str = "I0", representation: str = "compact",
                 direct: Optional[bool] = None, source: Optional[str] = None) -> Dict[str, Any]:
    """정규화한 팔 정체 사전과 그 해시(``arm_id``)."""
    from sim2d_gen3.share import BASELINE_SHARE_POLICIES
    ident = {"share": str(share), "share_options": dict(sorted((share_options or {}).items())),
             "protocol": dict(sorted(protocol_record.items())), "representation": str(representation),
             "queue": str(protocol_record.get("queue_discipline", "fifo")),
             "direct": bool(share in BASELINE_SHARE_POLICIES) if direct is None else bool(direct),
             "info": str(info), "profile": str(profile), "profile_hash": profile_hash,
             "source": source if source is not None else arm_source_sha256()}
    return {"identity": ident, "arm_id": hashlib.sha256(canonical_json(ident).encode("ascii")).hexdigest()[:12]}
