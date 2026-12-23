#!/usr/bin/env python3
"""管理跨工作流共享的 Swift Packages 缓存与 Package.resolved。

背景：使用 XcodeGen 的 App 仓库通常不提交 .xcodeproj 里的 Package.resolved；
每次生成工程后如果缺 Package.resolved，即使 SourcePackages 命中了缓存，xcodebuild 仍会
重新联网解析依赖图。本脚本把 SourcePackages 与 Package.resolved 统一存在同一个缓存目录，
命中精确缓存键时自动恢复 Package.resolved 并允许 xcodebuild 离线复用，彻底省掉重复解析。

子命令：
- prepare：生成工程之后、调用 xcodebuild 之前运行；恢复 Package.resolved 并输出
  source_packages / offline 到 GITHUB_OUTPUT。
- finalize：xcodebuild 之后运行；把新生成的 Package.resolved 同步回缓存目录；
  若工程根本不用 SPM 且传入 --clean-if-empty，则清理空目录避免上传空缓存。
"""
import argparse
import os
import shutil
import sys
from pathlib import Path


def resolved_in_project(project: str) -> Path:
    return Path(project) / "project.xcworkspace" / "xcshareddata" / "swiftpm" / "Package.resolved"


def has_cached_packages(source_packages: Path) -> bool:
    for subdir in ("checkouts", "artifacts"):
        target = source_packages / subdir
        if target.is_dir() and any(target.iterdir()):
            return True
    return False


def cmd_prepare() -> int:
    project = os.environ["PROJECT"]
    cache_dir = Path(os.environ["SPM_CACHE"])
    cache_hit = os.environ.get("SPM_CACHE_HIT", "").lower() == "true"
    manifest_hash = os.environ.get("SPM_MANIFEST_HASH", "").strip()

    source_packages = cache_dir / "SourcePackages"
    proj_resolved = resolved_in_project(project)
    cached_resolved = cache_dir / "Package.resolved"

    exact_hit = cache_hit and bool(manifest_hash)
    if exact_hit and not proj_resolved.is_file() and cached_resolved.is_file():
        proj_resolved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cached_resolved, proj_resolved)
        print(f"Restored cached Package.resolved into {proj_resolved}")

    offline = (
        exact_hit
        and proj_resolved.is_file()
        and (source_packages / "workspace-state.json").is_file()
        and has_cached_packages(source_packages)
    )
    print(f"SPM cache: source_packages={source_packages} hit={cache_hit} offline={offline}")

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as handle:
            handle.write(f"source_packages={source_packages}\n")
            handle.write(f"offline={'true' if offline else 'false'}\n")
    return 0


def cmd_finalize(clean_if_empty: bool) -> int:
    project = os.environ["PROJECT"]
    cache_dir = Path(os.environ["SPM_CACHE"])
    source_packages = cache_dir / "SourcePackages"
    proj_resolved = resolved_in_project(project)
    cached_resolved = cache_dir / "Package.resolved"

    if has_cached_packages(source_packages):
        if proj_resolved.is_file():
            cache_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(proj_resolved, cached_resolved)
            print(f"Saved {proj_resolved} into {cached_resolved}")
    elif clean_if_empty and cache_dir.exists():
        shutil.rmtree(cache_dir)
        print(f"No Swift packages found; removed empty {cache_dir}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage shared SPM cache and Package.resolved")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    fin = sub.add_parser("finalize")
    fin.add_argument("--clean-if-empty", action="store_true")
    args = parser.parse_args()

    if args.command == "prepare":
        return cmd_prepare()
    return cmd_finalize(clean_if_empty=args.clean_if_empty)


if __name__ == "__main__":
    sys.exit(main())
