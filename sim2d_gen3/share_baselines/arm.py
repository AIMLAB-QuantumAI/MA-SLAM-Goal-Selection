"""[Gen.3.7] 팔 식별자(명세 C9, 감사 A-I1 B3).

평가 조건 해시(``eval_condition_sha256``)는 소스 파일 내용을 포함해 소스 개정마다 바뀌고 공유 정책 옵션을 담지 않는다. 팔
식별자는 같은 조건의 서로 다른 공유 설정을 구별하기 위한 별도의 짧은 해시다:

    arm_id = SHA-256 앞 12자 of 정규 JSON(키 정렬, 구분자 "," ":", 공백 없음) of
    {"share", "share_options"(정규화), "protocol"(protocol_record), "representation", "queue", "direct", "info",
     "profile", "profile_hash", "source"}

정체의 각 값은 **유효 설정에서 구한다**(호출자가 따로 넣지 않는다).

* ``share_options``: 정책 옵션 스키마(``share.validate_options``)로 정규화한 값. 불은 bool, 정수는 int, 열거는 정해진 문자열이다.
  기본값은 넣지 않는다(준 옵션만). 같은 설정을 다른 형(예: ``8``과 ``8.0``)으로 주어도 같은 식별자가 된다.
* ``representation``, ``direct``: :func:`arm_traits`. 기존 정책(``all_pairs``, ``neighbor_relay`` 계열)은 지도 본문을 규약
  인코딩 그대로 싣고(``"json"`` 또는 ``"compact"``) direct를 쓰지 않는다. 기준선은 정책 클래스의 선언
  (``BaselinePolicy.arm_traits``: ``COM3`` 표현 태그와 direct 사용)이다. 표현 태그 0은 ``"compact"``, 그 밖의 태그는
  ``"com3:<번호>"``(``transport.COM3_REPR_*``), 지도를 보내지 않는 정책은 ``"none"``이다.
* ``queue``: ``protocol_record``의 ``queue_discipline``(없으면 기본 ``"fifo"``).
* ``source``: 선언 소스 집합(:data:`ARM_SOURCE_FILES`)의 줄바꿈 정규화 내용 해시(:func:`arm_source_sha256`). 개정 선언
  ``generations/revisions/Gen.3.7.md``가 동결 시점의 이 값을 기록한다. 없는 파일은 ``<missing>``으로 해시한다.

재계산: 결과 행의 ``arm_identity``를 :func:`arm_id_of_identity`에 넣으면 행의 ``arm_id``가 나와야 한다. 설정 사전에서 바로
구하려면 :func:`arm_id_from_setting`(조정 도구가 쓴다), 명령줄에서는 ``python -m sim2d_gen3.share_baselines.arm``.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

ROOT = Path(__file__).resolve().parents[2]
#: 팔 식별자의 ``source``에 들어가는 선언 소스 집합(공유 정책, 기준선, 표현 부호기, 전송, 환경, 이 모듈).
ARM_SOURCE_FILES = ("sim2d_gen3/share.py", "sim2d_gen3/share_baselines/__init__.py",
                    "sim2d_gen3/share_baselines/common.py", "sim2d_gen3/share_baselines/delta_crdt.py",
                    "sim2d_gen3/share_baselines/no_map.py", "sim2d_gen3/share_baselines/marble.py",
                    "sim2d_gen3/share_baselines/mocha.py", "sim2d_gen3/share_baselines/shi.py",
                    "sim2d_gen3/share_baselines/shi_codec.py", "sim2d_gen3/share_baselines/arm.py",
                    "sim2d_gen3/transport.py", "sim2d_gen3/env.py", "sim2d_gen3/rah_modules.py",
                    "sim2d_gen3/share_baselines/kang.py", "sim2d_gen3/share_baselines/iknap.py")
ARM_FIELDS = ("share", "share_options", "protocol", "representation", "queue", "direct", "info", "profile",
              "profile_hash", "source")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def arm_source_files_sha256() -> Dict[str, str]:
    """선언 소스 파일별 줄바꿈 정규화 SHA-256(없는 파일은 ``<missing>``)."""
    out = {}
    for rel in ARM_SOURCE_FILES:
        path = ROOT / rel
        out[rel] = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() if path.is_file() else "<missing>"
    return out


def arm_source_sha256() -> str:
    h = hashlib.sha256()
    for rel, digest in arm_source_files_sha256().items():
        h.update(rel.encode("ascii") + b"\0" + digest.encode("ascii") + b"\n")
    return h.hexdigest()


def normalized_share_options(share: str, share_options: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """정책 옵션 스키마로 정규화한 옵션(키 정렬). 기본 ``all_pairs``는 옵션을 받지 않는다."""
    from sim2d_gen3.share import validate_options
    return validate_options(str(share), dict(share_options or {}))


def arm_traits(share: str, share_options: Optional[Mapping[str, Any]], encoding: str) -> Dict[str, Any]:
    """유효 설정에서 구한 ``representation``과 ``direct``(모듈 설명)."""
    from sim2d_gen3.share import BASELINE_SHARE_POLICIES
    options = normalized_share_options(share, share_options)
    if share in BASELINE_SHARE_POLICIES:
        from sim2d_gen3.share_baselines import policy_class
        traits = dict(policy_class(share).arm_traits(options))
    elif options.get("representation", "compact") != "compact":        # S-REP-P: 제안 묶음의 Shi-R 표현(태그 1)
        if str(encoding) != "compact":
            raise ValueError(f"{share!r} representation={options['representation']!r} needs the compact encoding")
        traits = {"representation": "com3:1", "direct": False}
    else:
        # [Gen.3.10] 출처 구간 메타(태그 7)는 COM3 봉투의 표현 태그 0(본문은 compact)이므로 선언은 "compact"다.
        if options.get("relay_scope", "all") in ("origin", "own") and str(encoding) != "compact":
            raise ValueError(f"{share!r} relay_scope={options['relay_scope']!r} needs the compact encoding")
        traits = {"representation": str(encoding), "direct": False}
    if set(traits) != {"representation", "direct"} or not isinstance(traits["direct"], bool):
        raise ValueError(f"arm traits of {share!r} must be {{'representation': str, 'direct': bool}}: {traits!r}")
    return traits


def arm_id_of_identity(identity: Mapping[str, Any]) -> str:
    if sorted(identity) != sorted(ARM_FIELDS):
        raise ValueError(f"arm identity needs exactly the fields {ARM_FIELDS}: {sorted(identity)}")
    return hashlib.sha256(canonical_json(dict(identity)).encode("ascii")).hexdigest()[:12]


def arm_identity(*, share: str, share_options: Optional[Mapping[str, Any]], protocol_record: Mapping[str, Any],
                 profile: str, profile_hash: Optional[str], info: str = "I0",
                 source: Optional[str] = None) -> Dict[str, Any]:
    """정규화한 팔 정체 사전과 그 해시(``arm_id``). 표현, direct, 큐는 유효 설정에서 구한다(모듈 설명)."""
    options = normalized_share_options(share, share_options)
    record = dict(sorted(protocol_record.items()))
    traits = arm_traits(share, options, str(record.get("encoding", "json")))
    ident = {"share": str(share), "share_options": options, "protocol": record,
             "representation": traits["representation"], "queue": str(record.get("queue_discipline", "fifo")),
             "direct": traits["direct"], "info": str(info), "profile": str(profile), "profile_hash": profile_hash,
             "source": source if source is not None else arm_source_sha256()}
    return {"identity": ident, "arm_id": arm_id_of_identity(ident)}


def protocol_for(protocol: str, profile: str, encoding: str, routing: str = "etx",
                 protocol_params: Optional[Mapping[str, Any]] = None):
    """평가 하니스 ``eval_suite.make_protocol``과 같은 규칙의 ``ProtocolConfig``(legacy 프로필 덮어쓰기, 그 위에 조건 매개변수)."""
    from sim2d_gen3.experiment.levels import normalize_protocol_params, protocol_overrides
    from sim2d_gen3.transport import ProtocolConfig
    kw: Dict[str, Any] = dict(protocol_overrides(str(profile), str(protocol)))
    if protocol_params:
        kw.update(dict(normalize_protocol_params(dict(protocol_params))))
    return ProtocolConfig(str(protocol), encoding=str(encoding), routing=str(routing), **kw)


def arm_identity_from_setting(setting: Mapping[str, Any], profile: str, info: str = "I0",
                              source: Optional[str] = None) -> Dict[str, Any]:
    """설정 사전(``share``, ``options``, ``protocol``, ``encoding``, 선택 ``routing``, ``protocol_params``, ``queue``,
    ``representation``, ``direct``)에서 팔 정체를 구한다. 설정에 ``queue``·``representation``·``direct``가 있으면 유효 설정에서
    구한 값과 대조해 다르면 ``ValueError``(선언과 실제의 불일치)."""
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.transport import protocol_record
    params = dict(setting.get("protocol_params") or {})
    queue = setting.get("queue")
    if queue is not None and queue != "fifo" and "queue_discipline" not in params:
        params["queue_discipline"] = queue
    proto = protocol_for(setting["protocol"], profile, setting.get("encoding", "compact"),
                         setting.get("routing", "etx"), params)
    out = arm_identity(share=setting["share"], share_options=setting.get("options") or {},
                       protocol_record=protocol_record(proto), profile=str(profile),
                       profile_hash=profile_hash(get_profile(str(profile))), info=info, source=source)
    for key in ("queue", "representation", "direct"):
        if key in setting and setting[key] != out["identity"][key]:
            raise ValueError(f"setting {key}={setting[key]!r} differs from the effective {out['identity'][key]!r} "
                             f"of {setting['share']!r} (spec C9)")
    return out


def arm_id_from_setting(setting: Mapping[str, Any], profile: str) -> str:
    """조정 도구용: 설정과 프로필의 ``arm_id``(:func:`arm_identity_from_setting`)."""
    return arm_identity_from_setting(setting, profile)["arm_id"]


def protocol_record_of_config(config: Mapping[str, Any]) -> Dict[str, Any]:
    """[S3] 결과 행의 ``gen2.protocol_config``(``transport.protocol_asdict`` 형: 기존 규약에도 새 기준선 필드가 남는다)를
    ``transport.protocol_record`` 형으로 정규화한다. 팔 정체는 이 형으로만 계산한다(S3 사전등록 10절 3). 모르는 필드나
    ``ProtocolConfig``가 거부하는 값이면 ``ValueError``."""
    from sim2d_gen3.transport import ProtocolConfig, protocol_record
    try:
        return protocol_record(ProtocolConfig(**dict(config)))
    except TypeError as exc:
        raise ValueError(f"protocol_config is not a ProtocolConfig record: {exc}") from None


def all_pairs_identity_of_row(row: Mapping[str, Any], source: Optional[str]) -> Dict[str, Any]:
    """[S3] 기본 ``all_pairs`` 결과 행의 팔 정체 재계산(S3 사전등록 10절 3). 계약 C9대로 행에는 팔 키가 없으므로 행의
    ``protocol``, ``gen2.protocol_config``(:func:`protocol_record_of_config`로 정규화), ``link_profile``,
    ``link_record.profile_hash``, ``information_structure``와 동결 팔 소스 해시 ``source``로 :func:`arm_identity`를 구한다.
    행의 규약 이름과 설정의 이름이 다르거나 필드가 없으면 ``ValueError``."""
    gen2 = row.get("gen2") if isinstance(row.get("gen2"), Mapping) else {}
    cfg = gen2.get("protocol_config")
    link = row.get("link_record") if isinstance(row.get("link_record"), Mapping) else {}
    if not isinstance(cfg, Mapping) or not link.get("profile_hash") or not row.get("link_profile"):
        raise ValueError("row needs gen2.protocol_config, link_profile and link_record.profile_hash")
    if cfg.get("name") != row.get("protocol"):
        raise ValueError(f"row protocol {row.get('protocol')!r} differs from gen2.protocol_config {cfg.get('name')!r}")
    return arm_identity(share="all_pairs", share_options={}, protocol_record=protocol_record_of_config(cfg),
                        profile=str(row["link_profile"]), profile_hash=str(link["profile_hash"]),
                        info=str(row.get("information_structure", "I0")), source=source)


def observed_map_representations(env: Any) -> Dict[str, int]:
    """에피소드 동안 실제로 실은 지도 표현의 수. 기준선은 환경의 발행 집행 단계가(``_gen3_map_reprs``), 제안 계열의 표현
    민감도(S-REP-P)는 정책이(``map_representations``) 기록한다. 기록이 없는 기존 기본 경로는 빈 사전."""
    state = getattr(env, "__dict__", {})
    out: Dict[str, int] = dict(state.get("_gen3_map_reprs") or {})
    for label, count in (getattr(state.get("_gen3_share"), "map_representations", None) or {}).items():
        out[label] = out.get(label, 0) + int(count)
    return out


def check_arm_runtime(env: Any, identity: Mapping[str, Any]) -> None:
    """에피소드가 끝난 뒤 선언과 실제 송신을 대조한다(명세 C9). direct를 쓰지 않는다고 선언한 팔이 direct 메시지를 냈거나,
    실제로 실은 지도 표현(:func:`observed_map_representations`)이 선언한 ``representation``과 다르면 오류."""
    transport = getattr(env, "__dict__", {}).get("_transport")
    used = bool(getattr(transport, "_direct", ())) if transport is not None else False
    if used and not identity["direct"]:
        raise RuntimeError(f"share policy {identity['share']!r} sent direct messages but its arm declares direct=False "
                           "(spec C9: the arm identity must describe the run)")
    observed = observed_map_representations(env)
    if observed:                                         # 기록이 있을 때만(기존 기본 경로는 기록하지 않는다)
        declared = identity.get("representation")
        other = sorted(set(observed) - {str(declared)})
        if other:
            raise RuntimeError(f"share policy {identity['share']!r} sent map representations {other} but its arm "
                               f"declares {declared!r} (spec C9: the arm identity must describe the run)")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Recompute a Gen.3.7 arm identity (spec C9)")
    ap.add_argument("--share", required=True)
    ap.add_argument("--options", default="{}", help="normalized share options as JSON")
    ap.add_argument("--protocol", default="e2e_message_arq")
    ap.add_argument("--encoding", default="compact")
    ap.add_argument("--profile", default="rate1e4")
    ap.add_argument("--routing", default="etx")
    ap.add_argument("--protocol-params", default="{}", help="condition protocol parameters as JSON")
    ap.add_argument("--source-only", action="store_true", help="print the source hash and the per-file hashes")
    args = ap.parse_args(argv)
    if args.source_only:
        print(json.dumps({"source": arm_source_sha256(), "files": arm_source_files_sha256()}, indent=1))
        return 0
    setting = {"share": args.share, "options": json.loads(args.options), "protocol": args.protocol,
               "encoding": args.encoding, "routing": args.routing, "protocol_params": json.loads(args.protocol_params)}
    print(json.dumps(arm_identity_from_setting(setting, args.profile), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
