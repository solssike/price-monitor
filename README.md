## 概述
本项目是一
款 **聚焦 Cloud Studio 核心能力的 Node.js 演示模板**，集成「自动预览」「一键部署」与「基础 Web 服务」三大核心特性，无需本地配置环境即可快速体验 Node.js 开发与 Cloud Studio 云端工具链。其核心价值在于：
- **Cloud Studio 特性落地**：通过 `preview.yml` 实现「打开工作空间即自动启动服务+预览」，无需手动操作预览窗口；
- **Node.js 基础实践**：基于 Node.js 原生模块（`http`/`fs`/`path`）搭建静态文件服务与简单路由，适合新手理解后端基础逻辑；
- **一键部署简化**：内置 `deploy.yml` 配置，结合 Cloud Studio DeployKit 插件可快速部署到主流云厂商（如腾讯云、阿里云），无需编写复杂部署脚本。

适合场景：Node.js 新手入门学习、Cloud Studio 功能体验、快速搭建静态 Web 原型、云端开发流程验证。


## 环境配置
| 配置项                | 具体说明                                                                 |
|-----------------------|--------------------------------------------------------------------------|
| **Node.js 版本**      | 12.0.0 及以上（推荐 14.x LTS 版本，兼容性与稳定性最佳）                  |
| **开发环境**          | Cloud Studio（云端 IDE，已预装 Node.js、npm，无需本地安装任何工具）      |
| **核心依赖**          | Node.js 原生模块（`http`/`fs`/`path`），无第三方依赖，开箱即可运行       |
| **默认预览端口**      | 9000（与 `preview.yml`、`app.js` 配置同步，支持自定义修改）               |
| **部署支持**          | 适配 Cloud Studio DeployKit 插件，支持一键部署到 Serverless/ECS 等云资源 |
| **静态资源支持**      | 兼容 HTML、CSS、图片（PNG/JPG）、JS 等，统一存放于 `assets` 目录          |


## 项目结构
模板采用极简目录设计，文件职责清晰，关键文件均标注核心作用，便于快速理解与扩展：
```
.
├── app/                  # 核心应用目录（Node.js 服务与静态资源存放地）
│   ├── app.js            # 主程序文件：创建 HTTP 服务器、处理路由与静态文件响应
│   └── assets/           # 静态资源根目录
│       ├── index.html    # 默认首页：静态服务的入口页面，可自定义内容
│       └── static/       # 静态文件子目录（按类型分类管理）
│           ├── css/      # CSS 样式文件目录（示例：style.css）
│           └── img/      # 图片资源目录（示例：logo.png、二维码图片）
├── deploy.yml            # 部署配置文件：适配 DeployKit 插件，定义云部署参数
├── .vscode/              # Cloud Studio 专属配置目录
│   └── preview.yml       # 自动预览配置文件：控制服务自动启动与预览窗口触发
└── README.md             # 项目说明文档（本文件，含使用指南与问题解答）
```


## 使用说明
### 1. 运行示例程序（两种启动方式）
#### 方式 1：手动启动（适合调试）
1. **进入应用目录**：打开 Cloud Studio 终端，执行命令切换到 `app` 目录：
   ```bash
   cd app
   ```
2. **启动 HTTP 服务器**：执行 Node.js 主程序，启动服务：
   ```bash
   node app.js
   ```
3. **访问应用**：
   - 点击 Cloud Studio 右侧「端口管理」，找到端口 `9000`，点击「访问链接」；
   - 浏览器打开链接后，即可看到 `index.html` 页面的静态内容。

#### 方式 2：快速启动
你可以通过点击 JupyterLab 顶部的 **运行按钮** 快速启动。

<img src="img/image1.png" width=800px>

### 2. 访问与预览项目
1. 点击 Cloud Studio 右侧的 **【端口管理】** 按钮；
2. 找到端口 `9000`（开发服务器默认端口），点击对应的 **【查看预览】**；

<img src="img/output.png" width=600px>


### 3. 一键部署（基于 DeployKit 插件）
项目支持通过 Cloud Studio 内置的 DeployKit 插件，快速将服务部署到云厂商，步骤如下：
1. **安装 DeployKit 插件**：
   - 打开 Cloud Studio 左侧「插件市场」，搜索「DeployKit」；
   - 点击「安装」，等待插件加载完成（约 10-20 秒）。
2. **配置部署目标**：
   - 打开 DeployKit 插件面板，点击「新建部署任务」；
   - 选择目标云厂商（如「腾讯云 Serverless」「阿里云 ECS」），根据提示完成身份验证（如输入云厂商 API 密钥）。
3. **加载部署配置**：
   - 插件会自动识别项目根目录的 `deploy.yml` 文件，加载预配置的部署参数（如服务名称、运行环境）；
   - 如需修改部署细节（如部署地区、资源规格），可直接编辑 `deploy.yml` 后重新加载。
4. **执行部署**：
   - 点击「部署」按钮，插件会自动打包项目并推送至云资源；
   - 部署完成后，终端会显示「部署成功」及访问链接（如 Serverless 域名）。


## 常见问题解答
### Q1：如何修改服务器端口？
需**同步修改两个位置**，确保端口一致：
1. 修改 `app/app.js` 中的端口变量：
   ```javascript
   const PORT = 8080; // 改为目标端口（如 8080、3000）
   server.listen(PORT, () => { ... });
   ```
2. 修改 `.vscode/preview.yml` 中的 `port` 字段：
   ```yml
   apps:
     - port: 8080  # 与 app.js 端口保持一致
       run: node app
       root: ./app
   ```

### Q2：如何添加新的静态资源（如图片、CSS）？
以添加图片 `banner.png` 为例：
1. 将 `banner.png` 放入 `app/assets/static/img/` 目录；
2. 在 `index.html` 中通过「绝对路径」引用：
3. 重启服务（若已启动，按 `Ctrl+C` 停止后重新执行 `node app.js`），预览页面即可看到图片。

### Q3：自动预览功能不生效怎么办？
1. **检查配置文件**：
   - 确认 `.vscode/preview.yml` 存在，且 `autoOpen` 为 `true`；
   - 确认 `port` 与 `app.js` 一致，`run` 命令（`node app`）和 `root` 目录（`./app`）正确。
2. **手动触发预览**：
   - 按下 `CMD+Shift+P`（Mac）或 `Ctrl+Shift+P`（Windows）打开命令面板；
   - 输入 `preview`，选择「Preview: Open Preview Tab」，手动启动预览窗口。
3. **检查服务状态**：
   - 查看终端是否有 `Server running at http://localhost:9000` 输出；
   - 若无，手动执行 `cd app && node app.js` 启动服务后再尝试预览。

### Q4：部署时提示「身份验证失败」？
1. **检查 API 密钥**：确认输入的云厂商 API 密钥（如腾讯云 SecretId/SecretKey）正确，且具备「资源创建权限」（如 Serverless 部署需「SCF 全权限」）；
2. **核对区域与资源**：确保部署目标区域（如「上海」）支持当前资源类型（如 Serverless 函数），避免选择未开放的区域；
3. **参考官方文档**：访问 Cloud Studio DeployKit 文档（[链接](https://cloudstudio.net/docs/deploykit/overview.html)），查看对应云厂商的身份验证配置指南。



## 帮助和支持
### 1. 官方支持渠道
- [Cloud Studio 帮助文档](https://cloudstudio.net/docs/)。
- [本模板已内置 腾讯云智能编码工具CodeBuddy Code, 点击查看使用文档](https://cloudstudio.net/docs/guide/code_editing/productivity_plugin/codebuddycode/)
### 2. 用户反馈群
扫码加入 Cloud Studio 用户反馈群，获取实时技术支持：
- 腾讯云工程师群内答疑，解决 Node.js 服务启动、自动预览、一键部署等问题；
- 优先体验 Cloud Studio 上新功能，获取 Node.js 开发实战教程；
- 与其他开发者交流云端开发经验、项目优化技巧。

<img src="img/qr-code.png" width="270">