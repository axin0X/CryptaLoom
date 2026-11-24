# 发布流程（v1.1.0 已发布；v1.2.0 开发线未发布；v1.3 暂缓）

> 当前状态：最新已发布 tag/Release 为 `v1.1.0`；`main` 开发线 `__version__ = "1.2.0"` 尚未发布。`v1.3.1–v1.3.4` 因托管 GitHub Actions 额度耗尽**暂时跳过**，当前停在 v1.4 之前；不形成 1.3.x 版本线。本流程已于 2026-11-22 对 v1.1.0 执行；下面的 `<version>` 为占位符，供后续版本复用。**没有用户明确指令，不得为 v1.2.0 创建 tag、运行 Release workflow 或修改现有 v1.1.0 Release；也不得恢复或触发已暂停的 CI。**

## 1. 发布前闸门

发布负责人必须逐项确认：

- [ ] `src/cryptaloom/__init__.py`、根/Web/Desktop `package.json` 版本一致；
- [ ] `CHANGELOG.md` 有对应版本的 `[<version>]` 段（未发布变更保留在 `[Unreleased]`），`scripts/release_notes.py` 能提取；
- [ ] Python 全量测试、Ruff（lint + format）、mypy、覆盖率闸门（≥85%）通过；
- [ ] Web lint/format/typecheck/Vitest/build 通过；
- [ ] Playwright 双平台通过；
- [ ] `distribution` 与 `desktop` CI job 通过（`desktop` 当前仅做语法/运行时解析检查）；**当前托管 CI 因额度耗尽暂停，此项不能执行，以本地门禁替代并明确记录“未由 CI 验证”**；
- [ ] 检测 benchmark 在 development 与 heldout 上复跑，结果归档到 `docs/reports/benchmarks/`；
- [ ] 真实 OSS 试点报告已更新；
- [ ] 安全边界、兼容矩阵、安装文档与实际产物一致；
- [ ] 工作区无未跟踪构建产物或临时数据库。

## 2. 版本与标签

1. 更新 `__version__`、根/Web/Desktop `package.json` 与 CHANGELOG；
2. 提交 `release: v<version>`；
3. 创建 tag：

```bash
git tag -a v<version> -m "CryptaLoom v<version>"
git push origin v<version>
```

tag 必须严格等于 `v` + `__version__`。`release.yml` 会在发布前校验，不一致直接失败。当前 `__version__` 为 `1.2.0`；最新已发布 tag 为 `v1.1.0`。**v1.2.0 尚未发布；没有用户明确指令，不得创建 tag、运行 Release workflow 或修改现有 v1.1.0 Release。`v1.3.1–v1.3.4` 暂缓，不因跳过 v1.3 而创建 1.3.x tag。**

## 3. 构建产物

| Job | 产出 |
|---|---|
| `python-dist` | wheel、sdist、Windows/Linux 安装脚本、`SHA256SUMS` |
| `desktop` Windows | **不发布（ADR-0019）**：历史 1.0.0 为 `CryptaLoom-<version>-win-x64.exe`（NSIS，Electron 22）；当前 Electron 45.4.1 可由开发者本地构建，仅供自用/演示 |
| `desktop` Linux | **不发布（ADR-0019）**：历史 1.0.0 为 AppImage、deb（Electron 22）；当前 Electron 45.4.1 可由开发者本地构建，仅供自用/演示 |
| `publish` | GitHub Release、release notes、wheel/sdist/安装脚本 zip 与顶层 `SHA256SUMS`（安装脚本保留 `install/...` 目录结构） |

桌面壳的托管打包发布自 v1.1.1 起**暂停**，v1.2.0 维持（[ADR-0019](adr/0019-desktop-shell-local-restored.md)）：`release.yml` 的 `desktop` job 以 `if: ${{ false }}` 关闭，`publish` 也不依赖它；`ci.yml` 的 `desktop` job 只做源码语法检查与运行时解析检查，不构建安装包。本地开发可用 `npm run start --workspace cryptaloom-desktop` 运行、`npm run dist:win|dist:linux` 打包，但产物**不进入 Release**。恢复托管发布需用户明确指令、解决 CI 额度并完成签名/校验和策略。

wheel 必须包含 `cryptaloom/web/index.html` 和 assets；CI 在打包后解压 wheel 校验，否则发布失败。

## 4. 发布后验证

1. 从 Release 重新下载 wheel 和安装脚本（桌面安装包不随 Release 发布）；
2. 在干净的 Windows 用户目录执行安装、`doctor`、扫描 fixture、导出 JSON/HTML/SARIF；
3. 在干净 Linux HOME 执行安装脚本、`cryptaloom --version`、卸载；
4. 用本地 `npm run start --workspace cryptaloom-desktop`（或本地构建的安装包）验证桌面壳能连接本地服务、关闭后后端退出；这不作为发布产物验收；
5. 核对 `SHA256SUMS`；
6. 用 `uses: axin0X/CryptaLoom@v<version>` 在一个测试仓库运行 Action；发布前只能用 `@main` 做测试，不能当作稳定引用。

## 5. 回滚

- 删除错误 Release 或标记为 pre-release，不覆盖已发布 tag；
- 修复后发新 patch 版本；不要强制移动已公开 tag；
- 若数据库 schema 已升级，回退需恢复发布前备份；
- 在 CHANGELOG 记录回滚原因和受影响产物。

## 6. 签名与供应链

v1.0 起不提供 Windows 代码签名证书，安装包为 unsigned；至 v1.1.0 仍未引入签名。SHA256 校验只能证明下载完整，不能证明发布者身份。后续若引入签名，应新增 ADR，并同步 CI 密钥管理方案；不得把校验和宣传成代码签名。
