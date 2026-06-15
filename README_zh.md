# ExTilt — 更已用的Cryo-ET筛选工具

基于 Web 的冷冻电镜ET数据批量视觉检查工具。在缩略图网格中浏览Tilt Series，通过点击和拖拽标记不良图像，导出结果。

## 功能

- **缩略图网格浏览** — 自动对比度缩略图，批量浏览倾斜序列图像
- **点击拖拽选择** — 鼠标点击或矩形拖拽标记不良图像；Ctrl+拖拽取消标记
- **自动保存** — 标记自动持久化（500ms 防抖），无需手动保存
- **多审阅者支持** — 基于权重的文件夹分配，支持多人协作筛选
- **三种数据源模式**：
  - **Plain folders** — 任意包含图像文件的目录
  - **Relion AlignTiltSeries** — 读取 Relion 任务中的 `aligned_tilt_series.star`
  - **Relion ExcludeTiltImages** — 读取 `selected_tilt_series.star`，支持将标记写回 STAR 文件
- **IMOD 风格对比度** — Mean/SD 自动归一化（目标均值 150，标准差 45）
- **缩放和快捷键** — Ctrl+滚轮缩放，Ctrl+Z 撤销，预设尺寸按钮
- **后台缩略图预热** — 审查前预生成缓存，浏览即时响应
- **导出** — 纯文本导出所有已标记图像
- **局域网就绪** — 设计支持局域网内 3–4 人同时审查

## 快速开始

### 前提条件

- Python 3.11+ 和 [UV](https://docs.astral.sh/uv/)
- Node.js 22+

### 安装

```bash
git clone <repo-url> extilt
cd extilt

# 后端
cd backend && uv sync

# 前端
cd ../frontend && npm install
```

### 运行

```bash
./extilt.sh start     # 启动前后端服务
./extilt.sh status    # 查看运行状态
./extilt.sh stop      # 停止
./extilt.sh restart   # 重启
```

浏览器打开 `http://<局域网IP>:6869`。

### 配置

复制 `extilt.env.example` 为 `extilt.env`，按需修改：

```bash
cp extilt.env.example extilt.env
```

后端启动时自动读取 `extilt.env`。环境变量的优先级高于配置文件。所有可用变量参见 `docs/development.md`。

### 移动数据目录

所有 session 数据、标记和缩略图均存储在 `data/` 下。如需将其放置到其他位置（如更大的磁盘或网络挂载），在 `extilt.env` 中设置 `EXTILT_DATA_ROOT`：

```
EXTILT_DATA_ROOT=/mnt/nas/extilt-data/
```

然后迁移现有数据：

```bash
rsync -a data/ /mnt/nas/extilt-data/ && rm -rf data/
```

## 使用指南

### 1. 创建 Session

选择模式并输入目录路径：

| 模式 | 路径说明 |
|------|----------|
| **Plain folders** | 包含图像子目录的根目录 |
| **Relion (AlignTilt)** | Relion AlignTiltSeries 任务目录（包含 `aligned_tilt_series.star`） |
| **Relion (ExcludeTilt)** | Relion ExcludeTiltImages 任务目录（包含 `selected_tilt_series.star`） |

点击 "Create & Open" 时，程序会自动检测文件夹类型。如果检测结果与所选模式不一致，会弹出确认对话框。

### 2. Session 设置（可选）

分配审阅者和生成缩略图均为可选项——你可以直接点击 **Start Reviewing** 开始审阅。

**分配审阅者：** 默认单人独立工作，无需分配。如需多人协作，设置审阅者数量和权重比例（如 `2:1` 表示 2/3 和 1/3 的分配），然后点击 **Assign** 分配文件夹。

**生成缩略图：** 点击 **Build Thumbnails** 预生成缩略图缓存以加快浏览速度。不预生成则按需即时生成。

### 3. 审阅图像

点击 **Start Reviewing** 进入审阅界面：

| 操作 | 效果 |
|------|------|
| 点击缩略图 | 切换标记（选中/取消） |
| 拖拽矩形 | 选中区域内所有图像 |
| Ctrl + 拖拽 | 取消区域内所有图像的标记 |
| Ctrl + Z | 撤销上一次标记操作 |
| Ctrl + 滚轮 | 缩放缩略图 |

标记在最后一次更改 500ms 后自动保存。工具栏中的 "Marked" 计数器显示当前进度。

### 4. ExcludeTiltImages：应用到 STAR 文件

在 ExcludeTiltImages 模式下，标记需要排除的图像后，点击工具栏中的 **Apply to STAR**。此操作会重写每个序列的 STAR 文件，移除被排除的行。原始文件在修改前备份为 `.star.orig`。

### 5. 导出结果

点击工具栏中的 **Export marks**，打开一个纯文本列表，显示所有已标记图像（每行格式：`文件夹名/文件名`）。

## 文档

| 文档 | 面向读者 |
|------|----------|
| [使用指南](docs/usage.md) | 用户 — 详细操作说明 |
| [架构说明](docs/architecture.md) | 开发者 — 系统设计 |
| [开发指南](docs/development.md) | 开发者 — 环境搭建和配置 |
| [Relion 模式](docs/relion-mode.md) | 用户和开发者 — STAR 集成 |
| [Sessions](docs/sessions.md) | 开发者 — Session 生命周期和 API |
| [缩略图缓存](docs/thumbnail-cache.md) | 开发者 — 生成流程和性能 |

## 技术栈

- **后端**: Python 3.11+, FastAPI, Uvicorn, mrcfile, Pillow, NumPy
- **前端**: Vue 3, TypeScript, Vite, Pinia
- **存储**: 纯文本文件 + JSON（无需数据库）
- **图像格式**: MRC/MRCS/REC/ST, JPEG, PNG, WebP, TIFF, BMP

## 许可证

PolyForm Noncommercial 1.0.0 — 学术和非商业用途免费使用。商业使用需另行授权。
