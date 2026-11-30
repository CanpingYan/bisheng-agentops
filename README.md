# BISHENG AgentOps 端云协同实战

本仓库用一份零售经营例会 PPT 串起三个场景。员工在 Chat 中用云端应用问数，把指标交给桌面 Work 出稿，在同一 Work 会话中发起云端退货调查、下载 Word、补写 PPT。管理员可以进一步验证授权、模型用量、应用与技能升级，也可以通过 Vibe App《我的审查》体验按当前访问者查询模拟 OA 待阅事项。

演示环境使用 BISHENG 服务端 **v3.0.2** 和基于 DSH Desktop 的 BISHENG 企业客户端 **v1.3.0**。本仓库的经营指标、工单、门店复测、归因制度和 OA 身份均为合成材料。示例的接口与文件运行在自己的测试环境中。

![退货调查的云端流程，以及与桌面 PPT 的交接](docs/images/returns-workflow.png)

| 目录或文件 | 用途 |
| --- | --- |
| [workflows/](workflows/) | 两条正式演示工作流的画布模板，以及绑定到新实例工具的脚本 |
| [tools/](tools/) | 零售问数、退货归因和 Work 调用入口的 OpenAPI |
| [knowledge/](knowledge/) · [skills/](skills/) | 合成的退货分析制度，及可选的企业汇报规范技能 |
| [mock-server/](mock-server/) · [compose.mock.yaml](compose.mock.yaml) | 合成经营数据、退货证据、Word 报告、模拟 OA 和运行配置 |
| [vibe-app/](vibe-app/) | 《我的审查》只读 OA 收件箱、内置模拟接口和托管清单 |
| [examples/](examples/) | 本地走访纪要，及同一轮实测的四页首稿、Word、五页更新稿 |
| [config/](config/) | BISHENG 企业客户端接入配置片段 |

## 1. 安装 BISHENG 服务端和 Web 管理端

1. 安装 Git、Docker、Docker Compose V2 和 Bash。BISHENG 官方推荐宿主机至少 8 核、32 GB 内存。使用 Apple Silicon 或其他 ARM64 服务器时，按官方文档选同版本 ARM 镜像，包含沙箱及实际启用的可选服务。
2. 单独克隆 BISHENG 服务端源码并启动。官方 Compose 会同时启动 Web 前端、API、Worker 和存储服务。

   ```bash
   git clone --depth 1 --branch v3.0.2 https://github.com/dataelement/bisheng.git
   cd bisheng
   bash docker/install.sh
   cd docker
   docker compose ps
   docker compose logs -f backend backend_worker
   ```

3. 在浏览器打开 `http://127.0.0.1:3001`，新装实例按页面引导注册账号，再用管理员进入后台。若服务在另一台机器，改为实际可访问的主机名与端口。
4. 要接入企业客户端，将 [配置片段](config/bisheng-desktop.example.yaml) 合并到上游的 `docker/bisheng/config/config.yaml`，将 `dsh.platform_public_url` 换成桌面可访问的 HTTP(S) 源地址，例如 `https://work.example.com`。地址包括端口（如有），末尾无需路径。保存后在上游 `docker/` 下执行 `docker compose restart backend backend_worker`。
5. 已有兼容环境可以直接复用。确认 Web 管理页可登录，且 `docker compose ps` 中 Web、backend、backend_worker 等核心服务已就绪。正式网络应按官方部署要求配置 HTTPS、基础服务密码与访问边界。

[服务端 v3.0.2](https://github.com/dataelement/bisheng/releases/tag/v3.0.2) · [本版本 Docker 部署说明](https://github.com/dataelement/bisheng/blob/v3.0.2/docker/README.md) · [快速安装](https://www.dshdesktop.com/zh/enterprise/deployment/)

## 2. 安装桌面端，准备模型和试用账号

1. 下载与操作系统及 CPU 架构匹配的 **BISHENG 企业客户端**。打开后选「登录企业账号」，输入上一步的企业地址，在浏览器完成登录和授权，再回桌面客户端。 [客户端下载](https://www.dshdesktop.com/zh/enterprise/install/) · [v1.3.0 发布页](https://github.com/dataelement/bisheng-desktop/releases/tag/v1.3.0)
2. 在 Web 后台「模型管理」配置一个可用的对话模型及一个向量模型，并测试连通。本机实测的模型显示名称为 **MiniMax-M3.1-Flash**，以 OpenAI 兼容方式接入。文档知识库使用了 **BGE-M3** 做向量化。模型 ID、接入地址与供应商凭据按自己的部署填写，真实凭据只在平台管理界面或受控密钥服务中保存。
3. 在「客户端」的模型权限及积分设置里给试用账号分配即可用于 Work 的对话模型和有效额度。为了验证授权差异，另准备一个普通员工试用账号。
4. 在桌面「Work → 添加工作区」选一个独立的本地目录。把 [华南门店走访纪要](<examples/workspace/华南门店走访纪要.md>) 放进去。首次从头体验建议只放纪要，由 Work 生成本轮 PPT。只想体验调查时，可使用 [四页首稿](<examples/results/零售经营例会-首稿.pptx>)。
5. 在「构建 → 工具与技能」确认本组织已有可用的 PPT 制作技能。可在「技能」页上传示例 [SKILL.md](skills/retail-review/SKILL.md) 并授权试用账号。这份规则补充口径、版式和来源标记，文件制作由桌面已有的办公能力完成。

## 3. 启动最终版模拟业务服务

以下命令在本仓库根目录执行。如果 BISHENG 用官方 Compose 部署，优先使用同网络的容器路线。

1. 确认 BISHENG 已启动。默认网络为 `bisheng-network`。如需调整网络或地址，把 `.env.example` 复制为本机的 `.env`（如果已有就编辑已有文件）。
2. 启动三个接口所在的 mock 容器。

   ```bash
   docker compose -f compose.mock.yaml up -d --build
   docker compose -f compose.mock.yaml ps
   curl -fsS http://127.0.0.1:18781/healthz
   ```

3. 根据调用方选择地址。两个工具定义中的 `servers[0].url` 先替换成下表的地址，再导入 BISHENG。

   | 调用方 | 地址 | 用途 |
   | --- | --- | --- |
   | BISHENG 后端及 Worker | `http://retail-demo:18784` | 问数适配器。原始经营服务使用 18770，由适配器内部调用 |
   | BISHENG 后端及 Worker | `http://retail-demo:18781` | 取证、Word、模拟 OA |
   | 同机桌面客户端 | `http://127.0.0.1:18781` | Word 下载 |

   桌面与模拟服务分机时，将 `DEMO_REPORT_ORIGIN` 改成桌面可访问的报告源，在测试网络内配置防火墙或反向代理后重启 mock。Docker 里的 `retail-demo` 是容器 DNS 名，桌面下载使用独立地址。如果宿主端口 18781 已被占用，同时更新 `DEMO_REPORT_PORT` 和 `DEMO_REPORT_ORIGIN`。

也可以安装 Python 3.11 或更新版本，直接在本机运行模拟服务。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r mock-server/requirements.txt
python mock-server/run.py --host 127.0.0.1 --report-origin http://127.0.0.1:18781
```

此时同机原生 BISHENG 后端可使用 `127.0.0.1`，容器后端须使用实际可达的宿主或代理地址。例如在 Docker Desktop 中使用 `host.docker.internal`，并选择该容器能访问的宿主监听地址。该模式运行数据保存在 `.runtime/`。其中的模拟 OA 凭据由程序首次运行时生成。

## 4. 导入两组 API 工具并建设文档知识库

1. 在 Web 后台「构建 → 工具与技能 → API工具」，分别粘贴 [问数工具定义](tools/retail-visual.openapi.json) 和 [退货业务工具定义](tools/returns-business.openapi.json)。先按步骤 3 修改各自的 `servers[0].url`。使用合成测试网络的两个业务工具组采用无认证配置。保存前检查「可用工具」能解析出以下操作。

   | 工具组 | Operation ID |
   | --- | --- |
   | 零售问数 | `fetch_retail_visual_indicators`、`present_retail_visual_indicators` |
   | 退货业务 | `ret_analysis_evidence`、`ret_analysis_word`、`ret_analysis_distribute`、`ret_analysis_status` |

2. 在「知识 → 文档知识库」创建《退货原因分析制度库》，绑定步骤 2 的向量模型，上传 [退货原因分析口径](knowledge/returns-analysis-policy.md)。待文件索引完成后，用 `RET-ANALYSIS-2026-V1` 测试召回。应该看到两周原因编码覆盖率至少 80%，并要求 CRM 与独立门店实物复测互证的条款。

## 5. 在新实例绑定并导入两条工作流

1. 新建一个临时自定义工作流。将步骤 4 的两个 API 工具组分别拖入或加入一个工具节点，各选任意一个实际操作。先在本仓库下创建 `.runtime/`，再用画布右上角的「… → 导出工作流」将文件另存为 `.runtime/tool-probe.json`。临时画布只用于获得新实例的工具组引用，无需上线。
2. 把模板转换成可导入当前实例的文件。脚本按本机工具组 ID 绑定两条画布中的所有 API 节点，保留参数引用、条件分支和连线。

   ```bash
   python3 workflows/bind_tools.py .runtime/tool-probe.json --output-dir .runtime/import
   ```

3. 在「构建 → 应用」分别新建两个自定义工作流，打开画布，通过「… → 导入工作流」导入下表对应文件。模型和知识库引用是当前实例的配置，导入后在原节点选择。

   | 导入文件 | 应用名称 | 导入后补充 |
   | --- | --- | --- |
   | `.runtime/import/retail-visual.json` | 零售经营问数 | 选择模型节点的对话模型 |
   | `.runtime/import/returns-analysis.json` | 华南退货率上升原因分析 | 为正式及阶段分析节点选对话模型，在「检索退货原因分析口径」节点选择「文档知识库」及步骤 4 的《退货原因分析制度库》 |

4. 在画布点「运行」，任选下面场景的一个提示词进行预览。检查模型、工具及知识库全部生效后再上线，给试用岗位授予应用使用权限。若手动重新选择 API 工具，检查该节点的变量输入引用是否被重置，并按模板恢复。

## 6. 场景一｜云端问数，桌面生成 PPT

1. 在企业客户端「更多 → 应用」打开《零售经营问数》，在 Chat 提问。

   > 比较 2026 年 11 月 9 日与 11 月 16 日两周各区的销售额和退货率，画一张各区退货率对比柱状图。

2. 预期全国净销售额为 **1,000 → 1,050 万元**，全国退货率为 **5.30% → 6.38%**，华南为 **6% → 10%**。在同一会话追问「只看华南，改成折线图」，可沿用两周日期。要测试故障回退，在问句加「【模拟接口故障】」，检查图表与文字都明确写有「模型模拟」。输入「结束」关闭会话。
3. 回到正常取数的回答，复制「供本地材料接力的指标 JSON」。这一段用于 Work 制稿，前面的 ECharts 配置用于 Chat 渲染。进入本地 Work 工作区，先写下面的任务，再粘贴指标 JSON。

   > 结合下方从 Chat 查到的经营数据和工作区里的门店走访纪要，做一份四页可编辑的经营例会 PPT。依次写全国概览、地区贡献、退货风险、待核查事项。第三页点明华南异常。用白底、苹方简细体、深蓝顶线和青色底线，保存到工作区。

4. 打开 Work 生成的首稿，核对第三页的地区和两周日期。若本机缺少苹方，使用本机或团队母版指定的字体，后续新增页沿用同样字体与版式。 [四页首稿示例](<examples/results/零售经营例会-首稿.pptx>)

## 7. 让 Work 可以主动调用云端调查工作流

1. 在步骤 5 上线的「华南退货率上升原因分析」中，打开画布「对外发布」查工作流 ID。在「系统 → 服务账号」准备专用服务账号，给予目标工作流及其使用的工具和文档库所需权限。签发作用域为 `workflow:invoke` 的服务密钥。
2. 复制 [Work 入口工具模板](tools/returns-work-entry.openapi.json) 作为本机配置。把**所有** `__WORKFLOW_ID__` 改成当前实例的工作流 ID，把 `servers[0].url` 改为执行 API 工具的 BISHENG 后端可访问的平台源地址。官方 Compose 的同一网络可使用 `http://frontend:3001`，也可填写该后端可访问的平台入口。接口路径已包含在定义里。
3. 导入为第三组 API 工具。鉴权选择「API Key → Custom」，位置 header，名称 `Authorization`，值在平台界面填写形如 `Bearer <服务账号密钥>` 的真实值。若使用界面的 Bearer 类型，只填密钥。保存后赋予试用岗位对该工具的使用权限。真实密钥不写入工具 JSON、工作流或 README。
4. 在企业客户端刷新 Work 工具目录，确认「经营例会｜调查退货原因并出报告」可见。测试工具时检查第一次调用能进入输入等待。该工具登记到企业目录后，Work 能从自己的上下文选择调用，用户只需说明业务问题。

   | 调用顺序 | 字段与回执 |
   | --- | --- |
   | ① 启动 | 向 `POST /api/v2/workflow/invoke` 传 `workflow_id` 和 `stream: false`，取 `data.session_id` 以及 `input` 事件的 `node_id`、`message_id` |
   | ② 提交 | 沿用 `session_id`，带回该事件的 `message_id`，在 `input` 下以事件节点 ID 为键提交地区、基线周、本期周、快照 |
   | ③ 交付 | 读 `REPORT_DELIVERED` 对应输出消息中的报告号与 `report_url`。若答复停在交付处理节点，可按需复用最新等待事件查询阅知状态或结束交付 |

员工能否调用工具、服务账号能否访问工作流资源、报告地址能否由桌面下载，要分别验收。真实数据还需在服务端按发起人的可信企业身份授权，模拟下载地址只用于测试网络。

[开放工作流接口源码](https://github.com/dataelement/bisheng/blob/v3.0.2/src/backend/bisheng/open_endpoints/api/endpoints/workflow.py)

## 8. 场景二｜从 PPT 调查原因，接收 Word，再更新同一份 PPT

1. 保持步骤 6 生成首稿的同一个 Work 会话，直接发送。

   > 帮我查一下刚做的例会 PPT 第 3 页提到的华南退货率上升，看看原因，出一份 Word 分析报告。

2. 确认 Work 自行读取了华南和两周日期，在同一个云端工作流会话中调用工具并完成提交。正式快照 `reconciled` 对应报告 `RPT-HN-20261116-F`。再检查 Work 已下载并读到真实的 `.docx`。
3. 接着对同一个 Work 会话说。

   > 把刚下载报告里的主要原因补到这份 PPT，紧跟第 3 页插入一页，沿用它的版式、字体和页脚。写清每项贡献、现有证据和待确认的地方。另存成调查更新稿。

4. 验收四页变五页，新第 4 页的可编辑贡献表显示 **商品功能 +3.00、未编码 +0.82、物流破损 +0.32、色差 −0.14 个百分点**，合计 **+4.00**。工单和门店复测支持一条批次抽样线索。整批缺陷率与制造根因仍待核实。报告编号在新增页的页脚或备注可追溯。 [Word 示例](<examples/results/华南退货率上升原因分析报告.docx>) · [五页更新稿示例](<examples/results/零售经营例会-调查更新稿.pptx>)
5. 要验收条件分支，在应用中心直接运行调查工作流，用华南区、基线周 `2026-11-09`、本期周 `2026-11-16`。分别选择 `early` 和 `reconciled`。前者因原因编码与独立复测不足出阶段报告，后者命中制度后出正式报告。两个分支均可下载 Word。
6. 工作流在测试 OA 发出**阅知**记录。用下面命令让两位合成角色确认阅读，再在持有原云端会话的 Work 中查询。相同地区、周与快照会复用已交付的文档及 OA 通知。

   ```bash
   docker compose -f compose.mock.yaml exec retail-demo python oa_read.py \
     --data-dir /state --snapshot reconciled --role '华南区域经理' --role '售后负责人'
   ```

   使用 Python 本地启动时，运行 `python mock-server/oa_read.py --snapshot reconciled --role '华南区域经理' --role '售后负责人'`。确保该进程与已运行的 mock 使用同一状态目录。

## 9. 场景三｜验证授权、模型用量和能力升级

1. **工具授权。** 切到普通员工账号，确认已获授权后看得到调查工具并可发起调用。撤回该测试岗位的工具使用权，刷新客户端并再次验证。恢复权限后检查目录和调用结果。可分别对云端应用和文档知识库做最小权限对照。
2. **模型与用量。** 在「客户端」给测试账号配置可用模型和月额度。由该账号完成一次 Work 请求，在用量页面核对账号、模型与 token，观察余额变化。要验收额度耗尽后的阻断，可用单独的低额度试验账号。审计入口可按账号与时间核对平台已有的调用记录。
3. **应用升级。** 在同一个零售问数应用内另存版本，给试验副本的开场文字增加版本标识。运行相同的问题，确认预览及结果，再上线新版本，从原应用卡片重开会话确认。调查工具绑定的是工作流应用 ID。同一应用内升级时可用原工具入口回归。
4. **技能升级。** 导入可选的 [汇报规范](skills/retail-review/SKILL.md) 并授权给两个测试账号。保留原技能，编辑汇报要求后保存，分别以两个账号刷新技能列表并核对内容。PPT 更新时让 Work 读取该规范，核对新页注明报告编号。

## 10. 体验 Vibe App《我的审查》

1. 打开 [应用源码](vibe-app/)。应用名为《我的审查》，slug 为 `my-reviews`，对应本机实测的 `vibe-my-reviews`。它用 BISHENG 注入的租户和访问者身份查询内置的模拟 OA，支持按报告单、审批单筛选并查看详情。审批单是待阅样例，页面仅提供查看操作。

2. 准备 Python 3.11 和 BISHENG CLI。CLI 可按本机平台的安装指引操作，示例地址为 `http://127.0.0.1:3001/api/v1/dev-toolkit/install-guide.md`。在 BISHENG 后台为试用服务账号开通相应权限，提交托管应用时需要 `app:manage` scope。在终端登录，按交互提示输入该账号的密钥。

   ```bash
   bisheng login http://127.0.0.1:3001
   ```

3. 在仓库根目录启动本地预览，并打开 `http://127.0.0.1:18782/apps/my-reviews/`。预览中的服务账号映射到合成的华南区域经理，样例收件箱有一份批次核查审批单和一份退货分析报告。打开报告可核对退货率 **6% → 10%**、上升 **4 个百分点**。

   ```bash
   bisheng dev ./vibe-app --port 18782
   ```

   应用启动时会在进程内拉起 [模拟 OA 接口](vibe-app/mock_oa.py)。这里的待阅列表是独立样本，可跳过步骤 3 和步骤 8 直接预览。租户和用户的匹配规则也在该文件中。托管后，实际访问者的身份由 BISHENG 注入，使用被授权的企业用户通过平台入口打开应用。

4. 用官方 CLI 检查 [托管清单](vibe-app/bisheng-app.yaml) 和源码包。

   ```bash
   bisheng deploy --dry-run --no-agents-note ./vibe-app
   ```

5. 如需让同事从 Web 应用广场打开，由管理员先按部署说明启用 `app-runtime` 并配置应用入口，再提交应用并走平台发布审批。审批上线后，给试用岗位授予应用使用权，在 Web 工作台「发现广场 → 应用」打开《我的审查》。仓库采用源码包交付，部署时由目标平台构建运行环境。应用容器入口通过平台代理访问，代理负责注入可信的访问者身份。[应用工场部署说明](https://github.com/dataelement/bisheng/blob/v3.0.2/docs/architecture/14-app-factory-deployment.md)

   ```bash
   bisheng deploy --wait ./vibe-app
   ```

## 11. 常见复现问题

| 现象 | 核对位置 |
| --- | --- |
| 客户端登录回跳失败或没有可用模型 | 企业地址与 `dsh.platform_public_url` 一致，后端/Worker 已加载配置，账号具有模型权限与有效额度 |
| 工具返回网络错误 | 在 BISHENG 所在网络验证服务地址。官方 Compose 的平台容器调用 `retail-demo`，桌面下载调用 `DEMO_REPORT_ORIGIN` |
| 导入后节点失效或条件分支为空 | 用本实例临时画布重跑绑定脚本，导入绑定后的文件，检查两条画布的模型下拉、文档库以及节点变量 |
| Work 发现调查工具但调用失败 | 检查工具里的工作流 ID、鉴权类型、密钥 scope、目标工作流上线状态、服务账号资源权限和员工工具权限 |
| Work 下载 Word 返回 404 | 先完成调查分支并拿到报告号，核对业务 mock 的状态目录及桌面可访问的报告源 |
| 《我的审查》提示登录，或待阅列表为空 | 本地从 `bisheng dev` 的代理地址打开。托管后用获授权的企业用户从平台入口进入，并核对 `mock_oa.py` 中的模拟租户和访问者匹配规则 |
| 数字能对上，但更新稿版式不同 | 给 Work 原来的 PPT 和本轮 Word，要求直接沿用第 3 页母版，保持原四页内容，并重新核对新增页里的正负号 |

<a name="交流微信"></a>

## 学习资源与交流

| BISHENG 官方学习资源 | 项目交流微信 · 秋山墨客 |
| :---: | :---: |
| <img src="docs/images/bisheng-learning-qr.png" width="245" alt="BISHENG 官方学习资源二维码"> | <img src="docs/images/wechat-contact.png" width="300" alt="秋山墨客的微信二维码"> |
