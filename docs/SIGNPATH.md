# SignPath 免费签名接入

目标：让 GitHub Releases 里的 exe 带受信任的代码签名，用户下载后不再被 SmartScreen 拦截。

## 前置条件

1. 项目已公开在 GitHub（repo 公开）
2. LICENSE 里写清楚开源协议（本项目 MIT）
3. 仓库里能跑通 `python build.py`

## 步骤

### 1. 注册 SignPath

- 打开 https://signpath.io ，用 GitHub 登录
- 在 Organization 页面申请 **Open Source** 免费方案（Free for open source projects）
- 填写项目信息：仓库地址、用途、许可证

### 2. 审核通过后配置项目

在 SignPath 控制台创建：

- **Project**：slug 例如 `nami-wakeword`
- **Signing Policy**：例如 `release-signing`（绑定你的证书）
- **Artifact Configuration**：例如 `zip`（说明 artifact 里 exe 的路径规则）

### 3. 获取凭据

- **API Token**：SignPath → User Settings → API Tokens 生成
- **Organization ID**：Organization 页面可以查到

### 4. 配到 GitHub 仓库

- Settings → Secrets and variables → Actions
  - Secrets：`SIGNPATH_API_TOKEN` = 你的 token
  - Variables：`SIGNPATH_ORG_ID` = 组织 ID

### 5. 启用工作流里的签名步骤

把 `.github/workflows/build.yml` 末尾的 `Sign` 步骤取消注释，把 `project-slug` 等换成你自己的。

### 6. 触发构建

```bash
git tag v0.1.0
git push origin v0.1.0
```

Actions 会构建、上传 artifact、提交 SignPath 签名，回来后 `dist/signed` 里就是签好的包。

### 7. 验证

右键 exe → 属性 → 数字签名，能看到签名者。SmartScreen 不会再拦。

## 注意

- SignPath 的 GitHub Action 参数名可能随版本变化，以官方文档为准：https://signpath.github.io/
- 免费方案要求项目保持开源；闭源后签名会停
- 首次审核通常几天到两周
