#!/usr/bin/env python3
"""读取 App 仓库的 .ios-ci.yml，补上默认值并校验，输出一个 JSON 给后面的 job 用。

所有可复用工作流的第一个 job 都跑这个脚本，结果写进 GITHUB_OUTPUT 的 config，
后面的 job 用 fromJSON(needs.config.outputs.config).<键> 取值。
"""
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # runner 镜像不一定带 PyYAML
    import subprocess

    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--user",
                           "--break-system-packages", "pyyaml==6.0.3"])
    import site

    sys.path.append(site.getusersitepackages())
    import yaml

DEFAULTS = {
    "workdir": ".",
    "project": None,
    "scheme": None,
    "bundle_id": None,
    "display_name": "",
    "sync_command": "true",
    "generate_command": "true",
    "icon_path": "",
    "toolchain": {
        "xcode": "27.2",
        "simulator": "iPhone 18 Pro",
        "ios": "27.2",
    },
    "build_test": {
        "test_plan": "",
        # 快线 / 慢线：两份测试计划都写了，Build & Test 才按触发方式自动选范围（见 docs/config.md）
        "fast_test_plan": "",
        "full_test_plan": "",
        "screenshots_test_plan": "",
        "ui_test_target": "",
        "push_default_branch_suite": "ui",
        "accessibility_audit": "warn",
        "accessibility_test_pattern": "(?i)accessibility",
        "commit_recorded_snapshots": False,
    },
    "app_icon": {
        "commit_previews": False,
        "previews_dir": "DesignAssets/AppIcon/previews",
    },
    "testflight": {
        "entitlements_path": "",
        "entitlement_mode": "none",
        "extension_entitlements": {},
        "icloud_container": "",
        "expected_team_id": "",
        "artifact_prefix": "",
        "inspect_icloud": False,
        "acceptance_issue": False,
        "acceptance_checklist": ".github/release-checklist.md",
        "acceptance_extra": ".github/release-checklist-current.md",
    },
}

REQUIRED = ("project", "scheme", "bundle_id")


def merge(defaults: dict, values: dict, where: str) -> dict:
    unknown = set(values) - set(defaults)
    if unknown:
        fail(f"{where or '顶层'}里有不认识的键：{', '.join(sorted(unknown))}")
    merged = {}
    for key, default in defaults.items():
        value = values.get(key, default)
        if isinstance(default, dict):
            if not isinstance(value, dict):
                fail(f"{where}{key} 应该是一组键值")
            if default:
                value = merge(default, value, f"{where}{key}.")
        elif value is None and key in values:
            value = default
        merged[key] = value
    return merged


def fail(message: str) -> None:
    print(f"::error::.ios-ci.yml：{message}")
    sys.exit(1)


def main() -> None:
    path = Path(os.environ.get("CONFIG_PATH") or ".ios-ci.yml")
    if not path.is_file():
        fail(f"App 仓库里没有 {path}；从 ios-ci-workflows 的 templates/ 复制一份再改")
    raw = yaml.safe_load(path.read_text()) or {}
    if not isinstance(raw, dict):
        fail("顶层应该是键值")
    config = merge(DEFAULTS, raw, "")

    # 工作流可以用 REQUIRE 追加必填键，比如 App Icon 要 icon_path
    extra = [key for key in os.environ.get("REQUIRE", "").split(",") if key]
    for key in (*REQUIRED, *extra):
        if not config[key]:
            fail(f"缺少 {key}")
    for key in ("xcode", "ios"):
        if not isinstance(config["toolchain"][key], str):
            fail(f"toolchain.{key} 要加引号（如 '27.2'），不加引号 26.10 会被读成 26.1")
        if not re.fullmatch(r"\d+(\.\d+){1,2}", config["toolchain"][key]):
            fail(f"toolchain.{key} 要写完整版本号（如 27.2），不能只写大版本")
    toolchain = config["toolchain"]
    if toolchain["xcode"].startswith("26."):
        # Existing clients can pin Xcode alone and retain the 26.x simulator defaults.
        overrides = raw.get("toolchain") or {}
        if "simulator" not in overrides:
            toolchain["simulator"] = "iPhone 17 Pro"
        if "ios" not in overrides:
            toolchain["ios"] = "26.4"
    toolchain["runner"] = "xcode-27" if toolchain["xcode"].startswith("27.") else "macos-26"
    if config["build_test"]["push_default_branch_suite"] not in ("fast", "ui", "full"):
        fail("build_test.push_default_branch_suite 只能是 fast、ui 或 full")
    if config["build_test"]["accessibility_audit"] not in ("warn", "fail"):
        fail("build_test.accessibility_audit 只能是 warn 或 fail")
    mode = config["testflight"]["entitlement_mode"]
    if mode not in ("none", "required", "best-effort", "icloud-verified"):
        fail("testflight.entitlement_mode 只能是 none、required、best-effort、icloud-verified")
    if mode != "none" and not config["testflight"]["entitlements_path"]:
        fail("testflight.entitlement_mode 不是 none 时要写 entitlements_path")
    if mode == "icloud-verified" and not config["testflight"]["icloud_container"]:
        fail("testflight.entitlement_mode 为 icloud-verified 时要写 icloud_container")
    for appex, ent_path in config["testflight"]["extension_entitlements"].items():
        if not isinstance(appex, str) or not appex.endswith(".appex") or "/" in appex or "\\" in appex:
            fail(f"testflight.extension_entitlements 的键必须是扩展包名（如 Foo.appex），收到：{appex!r}")
        if not isinstance(ent_path, str) or not ent_path.strip():
            fail(f"testflight.extension_entitlements.{appex} 必须写 entitlements 文件路径")

    encoded = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(config, ensure_ascii=False, indent=2))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write(f"config={encoded}\n")


if __name__ == "__main__":
    main()
