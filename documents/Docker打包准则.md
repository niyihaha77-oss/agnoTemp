# Docker 镜像打包与交付

当前平台接收 **legacy 格式的标准 Docker archive**。上传文件为一个外层未压缩的 `.tar`，顶层直接包含 `manifest.json`。不要再套一层文件夹、ZIP 或 gzip。

**用户明确给出新打包方式时，以最新指示为准。** 先核对新格式、平台架构与验收条件，改用对应的构建和导出方法，同步更新脚本、校验、用例和交付说明。不要只改扩展名，也不要沿用与新要求冲突的 legacy 限制。

## 1. 在项目根目录生成

准备支持本项目多阶段构建的 Docker、Bash 和 Python 3.13。Windows 可用 Docker Desktop 的 Linux 容器模式、Git Bash 和 uv。镜像默认为 `agno-starter:latest`，目标平台为 `linux/amd64`。使用独立服务生成器时，镜像和文件名跟随服务名称。

开发机可先运行 `uv run --python 3.13 python scripts/check_env.py --require-docker` 检查本地开发工具、Linux 容器引擎和 Compose。下方命令使用 uv 调用 Python，实际打包时由构建脚本复核 Docker 服务端版本。

```bash
docker version --format '{{.Server.Version}}' &&
bash build_.sh dist &&
image_id=$(docker image inspect agno-starter:latest --format '{{.Id}}') &&
uv run --python 3.13 python scripts/docker_archive.py verify dist/agno-starter.tar --tag agno-starter:latest --image-id "$image_id"
```

平台要求制作镜像的 Docker **服务端版本 ≥ 1.11.2**。该数字是上传门槛，实际构建还需要支持多阶段构建、`--platform` 等选项的当前 Docker 环境。脚本读服务端版本，无法读取、格式异常或版本过低时立即退出。打包机须有足够空间同时容纳源归档、转换结果和单层临时文件。

| 路径 | 用途 |
| --- | --- |
| `dist/agno-starter.tar` | **只上传此文件** |
| `dist/agno-starter.tar.sha256` | 传输后核对完整性 |
| `dist/agno-starter.tar.verification.json` | 留存引擎版本、标签、镜像 ID、架构、层数、文件大小与 SHA-256 |

整段命令使用 Bash 与 uv。检查最终退出码为 0 且校验结果为 `passed`，再交付文件。构建脚本本身也支持将 `PYTHON` 指向 Python 3.13。省略输出目录时，`bash build_.sh` 在项目根写入同名文件。归档、校验值与报告仅作本地交付，不进 Git。交接时另记构建所用提交号和是否存在未提交的修改。

## 2. 构建和验收规则

1. [构建脚本](../build_.sh)先检查测试边界和引擎版本。[Dockerfile](../Dockerfile) 按[白名单](../.dockerignore)单独检查正式源码，编译前端并组装 Python 和 Nginx 运行镜像。按[资源交付范围](../README.md#资源交付范围)核对业务规则、前端导入资源和公开静态文件。三个测试目录及其夹具不进入构建上下文，运行镜像不带边界工具、真实环境文件或 Node 依赖。
2. 记录构建出的镜像 ID，用 `docker save` 输出单镜像临时包。`docker export` 导出的容器文件系统缺少镜像清单和层信息，不能用于本平台上传。参见 [Docker 镜像保存命令](https://docs.docker.com/reference/cli/docker/image/save/)。
3. [归档工具](../scripts/docker_archive.py)从源包读取配置和有序镜像层，保持配置原始字节与镜像 ID。源层支持原始 tar 和 gzip。按当前平台要求输出下列 legacy 结构。外层保持标准 tar，只有每个 `layer.tar` 的内容使用 gzip 压缩。不得混入 `oci-layout`、`index.json`、`blobs/` 或多余镜像。
4. 重新打开输出包，逐一核对标签、配置摘要、层路径、解压后各层的 DiffID、父层链及 `repositories`。转换成功后用 `docker load` 回灌，核对镜像 ID，全部通过才发布到目标目录。构建、保存、转换、验证或回灌失败立即停止，保留上次成功的归档。失败后不要把旧包当作本次产物。
5. 用[平台验收入口](../tests/README.md#本机平台验收)的 `platform --check-page` 检查部署页面、静态文件及全部已注册 Agent。每个 ID 都需有[验收样例](../tests/integration/smoke.py)，逐一核对 JSON 和流式结果。使用合成文本和免令牌的本机 `local` 配置。离线环境的 `smoke --check-page` 只验接口和静态文件。浏览器验收与目标平台实际上传分别记录。

同一输出目录一次只运行一个构建。脚本先备份旧摘要和报告，最后才替换 TAR。替换失败或收到可处理的中断信号时，会恢复已替换的配套文件，首次发布失败则清除本轮写出的配套文件。若出现 `Rollback failed`，保留报错中列出的恢复目录，暂停上传。断电、强制杀进程或恢复失败后，按第 3 节重新核验三个文件，结果不一致时在新目录重新构建。

```text
agno-starter.tar
├── manifest.json               Config、RepoTags、Layers
├── repositories                仓库标签对应最后一层
├── <配置摘要>.json             原镜像的配置
└── <每层的独立目录>/
    ├── VERSION                 1.0
    ├── json                    层标识、创建时间及父层
    └── layer.tar               gzip 压缩的文件系统层
```

结构参考 [Docker 1.11.2 镜像加载实现](https://github.com/moby/moby/blob/v1.11.2/image/tarexport/load.go)和 [Docker 24 的归档实现](https://github.com/moby/moby/blob/v24.0.9/image/tarexport/save.go)。如平台另有导入限制，以该平台的验收结果为准。

## 3. 独立复验与回灌

在脚手架根目录执行以下命令。第一条只读归档，无需 Docker 守护进程。独立复验结果应与构建报告中的标签、镜像 ID、层数和 SHA-256 一致。校验值须与交付方提供的可信记录比较。

```bash
uv run --python 3.13 python scripts/docker_archive.py verify dist/agno-starter.tar --tag agno-starter:latest &&
docker load -i dist/agno-starter.tar &&
docker image inspect agno-starter:latest --format '{{.Id}}'
```

回灌会更新同名本地镜像标签。需要保留目标机旧版本时先按原镜像 ID 另打标签。离线运行、健康检查和回退见[开发手册的部署与交付说明](Agent开发操作手册.md)。

```bash
(cd dist && sha256sum -c agno-starter.tar.sha256)
```

也可在 PowerShell 下核验传输后的文件。

```powershell
$expected = (Get-Content -Raw dist/agno-starter.tar.sha256).Split(' ')[0]
$actual = (Get-FileHash -Algorithm SHA256 dist/agno-starter.tar).Hash
if ($actual -ne $expected) { throw '镜像包完整性检查失败' }
```

## 4. 修改脚本后的定向验证

```sh
uv run --python 3.13 python -m tests check tests.packaging.test_build
uv run --python 3.13 python -m tests check tests.packaging.test_docker_archive
```

前者验证阶段失败中止和旧包保护，后者使用小型真实 tar 验证格式、重复层和内容损坏。交付真实平台包还须执行第 1 至 3 节。
