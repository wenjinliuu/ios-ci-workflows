# 发版：TestFlight 与验收

## 发版

- 推送 `v*` 标签（如 `v1.2.0`），或手动运行 **TestFlight**。
- 流程：verify（核对 Apple 注册）→ 测试门槛 → release（签名上传）→ acceptance（开验收 Issue）。
- **日常自测快发（`fast_ship: true`）**：手动点 TestFlight 时默认勾选，若该提交已有通过的 `fast` 测试直接复用，否则在同一台 macOS 机器上先跑完快线逻辑与合规单测、通过后直接归档上传，省掉第二次排队与重 UI 截图。
- **正式提审发版（推 `v*` 标签或取消 `fast_ship`）**：测试门槛查这个提交是否通过 `full`（或 `fast` + `ui`），查不到才现场跑一次全部测试，没通过就不签名。
- 所以发版前先确认要发的提交在 main 上的 Build & Test（慢线）是绿的；是红的就先修，不要靠发版时的现场测试碰运气。
- 第一次接入或 Apple 侧有改动时：先勾 `lookup_only` 核对 Bundle ID 和 App 已注册；再勾 `dry_run` 确认测试门槛和打包都能过（summary 里会写这次是复用了已有结果，还是现场跑了全部测试）。
- build number 冲突时手动运行并指定 `build_number`；版本号用 `marketing_version`。

## 验收清单

`.ios-ci.yml` 里 `testflight.acceptance_issue: true` 时，上传成功后会开一个“发版验收”Issue：

- **固定项**来自 `.github/release-checklist.md`：每次都要在真机上看的事（覆盖升级旧数据还在、提醒、iCloud、滑动流畅、深色和大字号、断网不崩）。
- **本次项**来自 `.github/release-checklist-current.md`：发版前由你按这次改动写，比如改了农历计算就加“核对下个月农历和节气”。

测试员在 Issue 里打勾、评论、配截图。下次开工先读最近的验收 Issue，按评论修问题；反复出现的问题加进固定项。

## 迁移测试

每发一个正式版，把这个版本生成的样例数据文件（如 `v1.0-sample.store`）存进测试的 `Fixtures/`，加一个测试用新代码读它并检查内容。用 iCloud 同步时还要想到新旧两个版本同时同步同一份数据。

## 上线后

崩溃监控：苹果的 MetricKit 和 Xcode 崩溃报告免费但反馈慢；上 TestFlight 后再接 Sentry。CI 全绿只代表“写了的测试都过了”，只覆盖一台模拟器、一个 iOS 版本。
