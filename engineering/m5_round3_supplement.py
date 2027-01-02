"""Generate Round 3 research summaries and authoritative references; do not assign scores."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'research/IRRM/stages/M5/M5-Round3'
SOURCE = PACK / '19项可测量性与证据矩阵.json'
DIAGNOSTIC = PACK / '公开矩阵诊断.json'
OUT_JSON = PACK / '19项测量扩展明细.json'
OUT_MD = PACK / '19项测量扩展明细.md'
NORMATIVE_DOC = Path('research/IRRM/proposals/RP-003/v0.2/M-RIA-RP-003_v0.2_M3_review.md')

# The original Round 3 matrix is a research summary, not verbatim frozen text.
SPECS = {
 'P01': ('已核验事实与事前界定的问题构成条件的实质符合度；必要条件被证伪时不得由其他条件抵消。', '规则版本；申请/事件时间线；补正入口与等效渠道记录；决定原件；每个逻辑条件的正反证据。', '锁定问题定义、规则版本和截止，保留各必要及限定条件的原始证据和反证。真实 M5 等级辨识研究按 RP-003 v0.2 §3 由至少三名独立评审员分别认定。', '相关制度文本和少量个案事实可公开；完整申请记录、等效渠道和最终处置通常需授权。', '必须由真人判定相邻等级是否有实质且可重复的内容差异；AI/规则引擎不能代替 P01 内容审议。', '高：逐案取证、隐私筛查和独立内容评审；一次配置可复用但适用性逐案核。', '把频次/严重度误当逻辑等级；结果泄漏；受访/投诉可见性偏差；把缺失当否定。', '合规配置下事实不能唯一确定时为 U；无配置或无合法中间级是配置阻断，不能编码 U。', '理论上可测但本轮无获批配置；真实适配取决于事项是否有可核中间条件。', '真实 M5 等级辨识研究中，至少三名独立评审员应在不知道 IRI 和其他评分的条件下分别认定。若仅二元或无实质中间级，按现行程序回送，不扩充等级。', '目前相关公开材料部分可定位，但不能据此完成配置或评分。', ('public_partial','human_judgment','currently_unreliable')),
 'S01': ('固定观察窗内事件影响对象及其匹配总体', '事件/对象去重台账；对象单位；同一截止窗总体目录；分子分母定义；覆盖和失测说明。', '可复算的事件 ID 与对象 ID；有效总体分母；单位和窗口；授权的去重/匹配程序。', '公开材料常给服务用户、参加者或访问人次，无法等同事件受影响去重对象；关联表需内部权限。', '需要真人先定对象与总体边界；去重、比例复算可自动。', '高：对象去重、总体边界核验和跨源匹配。', '人次替代唯一对象、分母漂移、群体边界错配、重复对象、只记录已响应者。', '缺关键对象或分母为 U；无事件并不自动为零；只有冻结窗口完整且正分母才能判零。', '公开源多可得代理指标，精确计算通常依赖组织日志和授权。', '事前冻结单位/窗口/总体，保留去重键于受控区，只发布核验后的聚合。', '9案计数 P=0,A=8,I=0,N=1；无一进入四臂。', ('public_proxy','internal_authorized','human_judgment','currently_unreliable')),
 'S02': ('锁定期间的去重事件次数与有效暴露量', '事件 ID/时间/去重规则；完整观察区间；有效机会/时间暴露；监测中断及纳排。', '来源日志和去重记录；正分母及单位；观察完整性证据；预先锁定的倍率。', '公开报道或投诉总数可定位；同期间完整事件及有效暴露通常是内部记录。', '真人选择符合机制的暴露单位并审查缺测；已锁定定义下计数可自动。', '中高：对齐时间、去重、监测完整度和暴露单位核验。', '报告/投诉率冒充发生率、观察窗长度差异、重复事件、监测强度不均。', '分子或正分母缺失为 U；完整窗口零事件且正分母才为零；非法分母拒绝。', '适用于事件枚举、暴露可定义场景；本轮多数只找到代理或未找到。', '记录监测完整度与偏差；不以外部新闻个数估计内部发生率。', '9案计数 P=0,A=3,I=4,N=2；授权依赖明显。', ('public_proxy','internal_authorized','human_judgment','currently_unreliable')),
 'S03': ('同一单位/事件的损害强度及可比强度依据', '对象—事件原始损害/受限功能；量纲、等级锚点；替代路径；时间拆分和缺失。', '原始事实及授权核验；预注册量纲/互斥类别；两个判断者对边界例复核。', '公开影响评估能给风险类别和推论，通常不能替代同一对象的实损与等效路径。', '必须由真人核验损害含义、权利/功能和类别锚点；统计汇总可自动。', '高：收集对象级资料、保护敏感数据、校准类别映射和复核边界。', '货币化偏差、权利种类不等值、把群体规模/频次重复计入强度、可见损害偏差。', '必要强度或对象缺失为 U；零样本为 U；不以预算或时长填补。', '同类服务/权限场景较适用；不能把不同权利简单相加。', '先写等量纲映射及反例，再做盲复核；不同量纲分开，不造总量。', '9案计数 P=2,A=3,I=2,N=2；不构成可比较样本。', ('public_partial','public_proxy','internal_authorized','human_judgment','currently_unreliable')),
 'S04': ('单次影响对对象的持续时长，按冻结聚合约定', '对象/事件受影响起点、恢复时点、恢复定义、未恢复截尾和时区。', '原始时间戳和业务恢复证据；无法恢复状态的截尾规则；独立时点核对。', '公开政策生效/修复日期不是对象层恢复时间；对象记录多需授权。', '真人确定功能恢复语义和边界；时间差可机械计算。', '高：跨源时间对齐、对象核查、仍未恢复事项的追踪。', '公告日期替代实际恢复、时区/时点错差、只纳完整恢复样本造成偏差。', '关键时点未知或无事件样本按冻结规则 U；已证实没有持续损伤且原记录充分才可判零。', '需明确可观测恢复状态；不能用行政政策期替代个体持续。', '记录右删失和失联，不将未结束事件记作零；做异日复核。', '9案计数 P=0,A=4,I=2,N=3；依赖对象级记录。', ('public_proxy','internal_authorized','human_judgment','currently_unreliable')),
 'N01': ('对目标决定必要且尚未由可靠证据回答的问题', '问题清单、拟决动作、必要性、已有证据检索范围/时间、适用性判断。', '事前锁定问题和决策用途；可重现检索式/日期/来源；专家复核既有答案是否适用。', '提案/咨询常公开问题和背景；内部研究清单、尚未公开材料和决策者约束可能受限。', '真人判断问题是否必要、现有答案是否适用；检索可复现但适用性不能全自动。', '中：检索与范围锁定，需两人复核重要性和证据适用性。', '研究者偏好性选问题、检索遗漏、把“未公开”误当“未知答案”或知识缺口。', '旧答案的可靠性/适用性或必要性不清时 U；已确认已有充分答案与已确认缺口分别表达。', '较适合有清晰待决动作的制度/项目；仅有宣言/一般主题不够。', '把“问题—决策动作—已有依据—未答状态”逐项登记，保留负向检索。', '9案计数 P=9；每案有可定位相关材料但仍未满足评分。', ('public_partial','internal_authorized','human_judgment')),
 'N02': ('新信息能否改变特定可行选择及其决策后果', '至少两个真实可行选项；待决要素；各可能答案如何改变选择；既有答案是否已足够。', '原截止决策模型/方案；每条“信息—选择—后果”链的来源及决策者约束；盲态复核。', '公开多选项和理由通常可找到；真实约束、已知信息以及反事实偏好可能内部受限。', '核心反事实和后果须真人判断并给理由；不能由意见数代替。', '中高：方案映射和理由评审，需逐案建立并复核反事实链。', '事后看结果倒推价值、把咨询支持当信息价值、遗漏“不改变选择”的负例。', '变化链或旧信息充分性未核即 U；K02 门槛独立，分数不能抵消。', '多路径且决策有待确定的项目较适用；单一已定路径应保留负/未知结论。', '在结果揭盲前登记两种以上结果情形与行动映射，纳入可能无新增价值的反例。', '9案计数 P=6,A=3,I=0,N=0；P 仍只是部分资料定位。', ('public_partial','internal_authorized','human_judgment')),
 'C01': ('有权组织可实际改变结果的控制点覆盖', '控制点、对象、权源/版本、授权/委托范围、组织边界和时点。', '正式法令/章程/委托原件；权限适用解释；跨组织协作协议；实际生效时间。', '法律职责和组织章程可公开一部分；内部授权、执行委托及跨单位协作须核。', '真人判断条款与实际控制点是否对应，必要时法律/治理专家复核。', '中：权源定位易部分自动，语义、实际授权和执行边界需复核。', '名义权限误作实际可控、把外部监管权计入本组织、旧版本适用。', '适用权限/协作未核为 U；确认无权限才是负面事实；不创设访问许可。', '小组织若有清晰本地职责可尝试；跨平台事项须拆开权限主体。', '制作逐控制点权源表并由组织权责人核对，另列数据访问许可。', '9案计数 P=9；均是部分公开权限材料，不等于真实授权。', ('public_partial','internal_authorized','human_judgment')),
 'C02': ('具体干预路径与可控机制、观察结果之间的有据关联', '行动→控制点→预期结果链；比较基线；适用边界、反例、失效条件。', '原方案版本；权限证据；可证伪预测；替代路径和停止规则；观测计划。', '公开项目/影响评估常给机制叙述；未提路径、执行条件和失效边界常需内部材料。', '真人评判机制是否可信、是否将行动与研究方法混淆；结论需有反例。', '高：建立/复核机制图和可检验结果，不能仅按候选方案数。', '把相关性当因果、只保留有利路径、方案选择后的合理化。', '重要前提/权限或排除未核为 U；“无明确路径”须在覆盖充分时才成立。', '对可操作流程或政策修改可尝试；愿景表述不足。', '固定最多可行路径与明确对照/失效条件，委托盲审。', '9案计数 P=8,A=1；过程材料较易定位，实质关联仍需判断。', ('public_partial','internal_authorized','human_judgment')),
 'R01': ('研究对象、事项、范围和截止资料与待决问题的匹配', '目标对象/群体、期间、事项环节、纳排规则、原截止和边界变化依据。', '预先冻结范围表；每一要素与待决问题映射；来源和排除理由。', '公开提案常有大致对象/期限；细粒度纳排及真正研究总体需受限或专门记录。', '真人判断范围是否对应决策问题及是否漏掉重要组；结构完整性可自动核。', '中：先锁分母及范围，跨角色复核边界。', '按资料容易程度缩小总体、事后改范围、将服务总量当受影响人群。', '边界理由无法核实为 U；已核明确遗漏/无关扩张才按原操作计。', '有定义问题即可尝试；不因公开总人群存在就直接赋值。', '用范围变更日志和纳入/排除理由审计，保持原截止。', '9案计数 P=8,A=1；公开目标范围常可见但依据不完整。', ('public_partial','internal_authorized','human_judgment')),
 'R02': ('按适用风险类别识别重大成本/限制风险的初筛充分性', '风险类别、受影响对象、机制、已有核查、未覆盖项与下一步。', '正式风险/影响附件；类别适用性表；来源引用和忽略风险理由；核验责任。', '官方 EIA、隐私/预算附件可直接定位一部分；执行限制和完整登记多为内部。', '真人评判类别适用性和遗漏重要性；不能按风险条数计分。', '中高：矩阵逐项核对，需跨隐私/财务/业务复审。', '公开报告篇幅偏差、事后补写风险、把“识别”误作已缓解或净收益。', '适用性或初筛事实未核为 U；重大遗漏需有覆盖充分的证据。', '有规则、项目、服务影响均可能适用；风险清单不能替代最终成本收益。', '风险矩阵登记源文件版本、被影响组、机制和核查动作，明确“未缓解”。', '9案计数 P=8,A=1；是较容易发现公开片段的项，但未证实完整性。', ('public_partial','internal_authorized','human_judgment')),
 'E01': ('已取得证据的来源、形成过程、版本和内容完整性可信度', '原始记录/版本、签发/修改信息、时间、哈希、持有链、事实映射和去重。', '固定原件；摘要和签发元数据；版本链；独立重取或保管/形成过程佐证。', '公开官方 PDF/网页修订可核部分；动态页、内部表及形成链需授权验证。', '真人核来源和意义；哈希复算可自动但不证明事实为真。', '中高：逐件复取/核验链和语义；单纯摘要计算成本低。', '网页变更、原件缺页、来源权威误当真实性、只收有利记录、哈希错觉。', '真实性/形成过程未核为 U；没有已得原件是空分母而非零；造假由 H05 独立处理。', '公开稳定原件可核片段；机构原始凭据需合法访问且不把公开文本延伸为内部链。', '保存版本/取得日期/哈希/核验者/限制；抽样复取并记录失败。', '9案计数 P=9；只证明有可定位原文，不证明完整保管链。', ('public_partial','internal_authorized','human_judgment')),
 'E02': ('已取得记录相对事前必要记录/字段清单的覆盖比例或状态', '需求 ID、应有总体/字段/窗口、实际取得、缺失原因和核销结果。', '事前冻结完整需求清单；受控原始索引/逐件收件核销；分母证据。', '公开目录和附件只能提示记录；完整“应有清单”及获准实际收到量通常内部。', '真人定必要记录边界和缺失原因；成表核销可自动。', '高：先建总体需求清单，再逐项核销并复核。', '把不存在、拒绝访问、未公开、搜索失败混合；不完整分母导致虚高覆盖。', '应有总体/记录存在与否未核为 U；确认缺项才记缺失，不与真实性混淆。', '正式案卷相对容易核一部分；临时/历史组织可能未留需求清单。', '拆分“记录不存在/不可合法取得/未定位/已取”，保留分母证据和权限边界。', '9案计数 P=0,A=0,I=1,N=8；最依赖实际记录框架的一项。', ('internal_authorized','human_judgment','currently_unreliable')),
 'E03': ('明确主张对应的样本/记录选择机制与目标总体适用性', '主张、目标总体、抽样框、时间/情境、选择机制、未响应与缺失。', '抽样框和规则；去重原计数；相应人口/对象基准；不响应和可见性诊断。', '公开咨询方法和意见数常见；内部受影响总体/覆盖率及原始去重数需授权。', '真人判断主张范围和偏差对适用性的影响；计算需透明分母。', '高：主张逐项匹配、样本框/偏差核验。', '自愿响应、组织宣传渠道、重复提交、事后泛化、样本数大造成代表性错觉。', '样本机制/目标未核为 U；有明确偏差才可判其处理不足，不能自动降级所有主张。', '个案只针对个案较易；政策/人群外推需更高证据。', '每个主张绑定目标及样本框，分开提交数、独立人、覆盖和非响应。', '9案计数 P=1,A=7,I=0,N=1；代理数据很常见但范围不等价。', ('public_proxy','internal_authorized','human_judgment','currently_unreliable')),
 'E04': ('独立获准人员能否重建从证据到事实、判断和计算的链条', '证据 ID→原子事实→规则/代码→得分/决定的链接、版本、权限与复算结果。', '完整链清单和版本；独立访问/身份范围；独立重放/复算记录；问题和差异日志。', '公开稳定文件能核部分；受限原件、权限日志与可重放链需组织同意。', '真人判断路径是否充分且复核者真正独立；哈希、自动重放辅助而不能证明权限。', '高：另设核验角色，重复复取/运行并处理分歧。', '同一操作者自证独立、权限范围越界、引用断链、脚本版本错或只重放合成数据。', '路径/权限状态不明为 U；确认不能合法追溯才是负向；不绕过私有访问。', '已有固定版本制度材料可局部核查；整套真实链需要独立受权环境。', '由独立保管者抽检链和权限日志，分公开与受限链做结论。', '9案计数 P=9；公开部分可重取不能证明真正独立访问。', ('public_partial','internal_authorized','human_judgment')),
 'F01': ('拟研究实际任务所需角色的能力、可用性、独立性和安排', '角色 ID/责任、任务能力依据、可用人时、冲突/接触、同意与替补。', '实际任命/同意；资格证据；日程/工作量；冲突及回避决定；独立核验。', '公开职位名单只能说明组织存在人员；本研究适任安排、同意与冲突为内部/个人资料。', '必须由真人确认资格、冲突及同意；不从组织人员总数推断。', '中：筛选/访谈/回避审查和排班，敏感资料需严格隔离。', '把职位等同能力、忽视时间冲突、利益冲突遗漏、仅招易参与者。', '可用性或冲突状态不清为 U；确认缺员可记未满足，但不因仓库没有记录说现实无人。', '各类组织原则上可尝试最小角色配置；独立组人数仍按冻结门槛。', '匿名资格台账、分角色任务清单和回避审查，身份信息仅受控保存。', '9案计数 P=0,A=9,I=0,N=0；公开岗位是代理，非评审员证据。', ('public_proxy','internal_authorized','human_judgment')),
 'F02': ('研究所需数据字段在指定目的/角色/地点/时段的合法可达性', '数据 ID/字段、控制者、许可、访问方式、期限/撤回、操作环境和用途。', '有效授权原件/引用；合法权限核验；最小范围和执行试读证明；撤回/删除办法。', '公开链接或隐私条款不授权本项目；核心证据可能内部或依法不可外传。', '权限范围与实际用途对应性需真人/组织法务确认；访问冒烟测试可记录但不替代授权。', '高：申请、权限谈判、安全环境、访问和撤回演练；等待时间另计。', '把公开可见误当数据许可、旧许可、目的外复用、数据最小化失误、未记录拒绝/撤回。', '许可/路径/范围不清为 U；已知无许可则不得访问/评分且条件未满足，不能绕过。', '内部资料场景强依赖；纯公开研究也须明确公开来源的用途界限。', '先取得最小权限许可和真实范围清单；记录拒绝/到期；不复制原始敏感资料到 Git。', '9案计数 P=0,A=0,I=7,N=2；没有登记许可；不等于机构拒绝。', ('internal_authorized','currently_unreliable')),
 'F03': ('冻结方法能否在许可、材料、比较和分析条件下回答问题', '问题—变量—观测窗—比较/反事实—偏差控制—异常流程—分析链。', '研究方案和操作手册；干跑/桌面演练；可取得数据证明；版本及独立审阅。', '公开评估可提供设计片段；可执行数据提取计划与实际能力可能内部。', '真人专家审查可回答性、偏差与边界；代码验证结构不证明方法有效。', '中高：方案复审、模拟演练和修订；适用性有组织/问题特异性。', '用政策实施结果冒充方法验证、只检验易观测端点、未登记异常或随结果变更方法。', '可行性未核为 U；明确方法不足为负，不能与干预有效性混淆。', '只要问题可观察可用简化方法；不强制复杂统计。', '在真实输入前锁分析计划，做数据可得性演练并留失败轨迹。', '9案计数 P=2,A=7,I=0,N=0；方法资料常只是代理/背景。', ('public_partial','public_proxy','internal_authorized','human_judgment')),
 'F04': ('各类非人员资源的需求、时点、批准和可用条件', '预算/金额、工期、设施、系统、许可各自单位，需求量和正式承诺可用量。', '授权预算或资源承诺、时间安排、设施/系统可用证明、替代/超限处理。', '公共预算和政策节省目标不等同研究预算；实际预留、内部工时/系统需授权。', '真人/组织负责人确认资源可调配与预算权限；不同量纲不可相加。', '中：需财务/业务核实并对照用途；机会成本估计另作假设。', '政策节省冒充研究资源、预算承诺误当现金可得、跨单位合并、只登记单次成本。', '可用量、用途或时点不明为 U；经核不足才为未满足；FS03/FS04 仍独立。', '小团队也可用轻量资源，但需实际承诺而不是组织规模推断。', '分别列人时、经费、设备、场地、技术和审批；设停止/超限规则。', '9案计数 P=0,A=9,I=0,N=0；可见预算/职责属代理，非本研究资源。', ('public_proxy','internal_authorized','human_judgment')),
}

FIELDS = ('measurement_object','required_raw_data','minimum_evidence','public_internal_dependency',
          'human_judgment','cost_and_repeatability','error_and_bias','unknown_condition',
          'feasibility','improvement','nine_case_observation','classification')

def normative_sections():
    headings = re.findall(r'^### (M2-([A-Z][0-9]{2}) [^\n]+)$',
                          (ROOT / NORMATIVE_DOC).read_text(encoding='utf-8'), re.MULTILINE)
    sections = {indicator: heading.lower().replace(' ', '-') for heading, indicator in headings}
    if len(headings) != len(sections) or set(sections) != set(SPECS):
        raise ValueError('Expected one normative section for each of the 19 indicators')
    return {indicator: f"{NORMATIVE_DOC.as_posix()}#{anchor}"
            for indicator, anchor in sections.items()}


def check(ok, message):
    # Runtime validation stays active under python -O/-OO.
    if not ok:
        raise ValueError(message)


def build():
    source = json.loads(SOURCE.read_text(encoding='utf-8'))
    diag = json.loads(DIAGNOSTIC.read_text(encoding='utf-8'))
    check(len(source['rows']) == len(SPECS) == 19, 'Expected 19 Round 3 source rows')
    sections = normative_sections()
    rows=[]
    for summary in source['rows']:
        ident=summary['id']
        vals=SPECS[ident]
        counts=diag['by_indicator'][ident]
        p,a,i,n=(counts[x] for x in ('P','A','I','N'))
        public_level = 'direct_partial' if p else ('proxy_only' if a else ('authorized_only' if i else 'not_located'))
        data=dict(zip(FIELDS, vals))
        data['availability_counts'] = {'P':p,'A':a,'I':i,'N':n}
        data['nine_case_observation'] = f'P={p}, A={a}, I={i}, N={n}（共9案；只表示公开定位分类，不表示评分资格）'
        data['public_internal_dependency'] = summary['public'] + '；受限侧：' + summary['restricted']
        data['unknown_condition'] = summary['unknown_and_effect']
        data['public_measurement_level'] = public_level
        data['classification'] = list(data['classification'])
        rows.append({'id':ident, 'name':summary['name'],
                     'research_summary':summary, 'normative_reference':sections[ident], **data})
    return {'mode':'M5_R3_REVIEW_ONLY_NO_SCORE','version':'1.1',
            'research_summary_notice':'研究摘要原样来自 Round 3 矩阵，并非规范原文；以逐项规范引用为准。',
            'categories':{
        'direct_partial':'公开原件中能定位至少一段操作相关材料，但不能据此称完整指标可评分',
        'proxy_only':'只定位代理或上下文，不能代替冻结口径事实',
        'authorized_only':'当前证据需授权端/内部记录核验；不表示记录已存在或许可已获',
        'not_located':'此样本未定位，不作不存在/零值判断',
        'human_judgment':'冻结定义包含不可由 AI 代替的真人语义、适用性或独立判断',
        'currently_unreliable':'在当前九案/配置/许可条件下不能可靠用于四臂，不代表理论普遍不可测'},
        'source_file':SOURCE.name,'diagnostic_file':DIAGNOSTIC.name,'rows':rows}

def validate(matrix):
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    check(len(matrix['rows']) == 19, 'Expected 19 supplement rows')
    check([r['id'] for r in matrix['rows']] == [r['id'] for r in source['rows']],
          'Supplement indicator order does not match the Round 3 matrix')
    sections = normative_sections()
    for row, summary in zip(matrix['rows'], source['rows']):
        check(row['research_summary'] == summary, f'research summary changed: {row["id"]}')
        check(row['normative_reference'] == sections[row['id']],
              f'normative reference changed: {row["id"]}')
        check(all(row.get(k) for k in FIELDS), f'missing detail: {row["id"]}')
        check(sum(row['availability_counts'].values()) == 9,
              f'availability counts must total 9: {row["id"]}')
        check(row['public_measurement_level'] in {'direct_partial','proxy_only','authorized_only','not_located'},
              f'invalid public measurement level: {row["id"]}')
        check(all(x in {'public_partial','public_proxy','internal_authorized','human_judgment','currently_unreliable'} for x in row['classification']),
              f'invalid classification: {row["id"]}')
    return True

def markdown(matrix):
    lines=['# 19 项测量扩展明细','',
      '**只读补充**：每行的研究摘要原样来自 Round 3 矩阵，并非冻结规范原文。定义和操作以逐项链接的 RP-003 v0.2 条文为准。本表没有赋分、没有改定义/权重/70 分阈值/准入门槛。P/A/I/N 是九案公开定位标签；P 不代表完整测量，I 不代表已获许可，N 不代表事实为零。分类可重叠。','',
      '## 汇总口径','',
      '| 指标 | 公开资料现状 | 九案 P/A/I/N | 主要分类 |','|---|---|---:|---|']
    for r in matrix['rows']:
      lines.append(f"| {r['id']} {r['name']} | {r['public_measurement_level']} | {r['nine_case_observation'].replace('（共9案；只表示公开定位分类，不表示评分资格）','')} | {', '.join(r['classification'])} |")
    lines += ['', '所有 19 项在本轮固定九案中均未形成可用的真实四臂评分；分项 P/A/I/N 只说明已定位的证据类型。','']
    for r in matrix['rows']:
      summary = r['research_summary']
      lines += [f"## {r['id']} {r['name']}",'',
        f"- **定义与测量判断（研究摘要）**：{summary['definition']}",
        f"- **操作要点（研究摘要）**：{summary['operation']}",
        f"- **测量对象**：{r['measurement_object']}",
        f"- **必要原始数据**：{r['required_raw_data']}",
        f"- **最低证据**：{r['minimum_evidence']}",
        f"- **公开/内部依赖**：{r['public_internal_dependency']}",
        f"- **真人判断**：{r['human_judgment']}",
        f"- **成本与重复性**：{r['cost_and_repeatability']}",
        f"- **误差与偏差**：{r['error_and_bias']}",
        f"- **Unknown 条件**：{r['unknown_condition']}",
        f"- **现实可行性**：{r['feasibility']}",
        f"- **改进方向**：{r['improvement']}",
        f"- **九案观察**：{r['nine_case_observation']}",
        f"- **分类**：{', '.join(r['classification'])}",
        f"- **冻结规范原文**：[RP-003 v0.2 · {r['id']}]({'../' * len(PACK.relative_to(ROOT).parts)}{r['normative_reference']})",'']
    return '\n'.join(lines)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    matrix=build(); validate(matrix)
    if args.check:
        current=json.loads(OUT_JSON.read_text(encoding='utf-8'))
        check(current==matrix, 'saved JSON supplement does not match regenerated matrix')
        check(OUT_MD.read_text(encoding='utf-8')==markdown(matrix),
              'saved Markdown supplement does not match regenerated matrix')
    else:
        OUT_JSON.write_text(json.dumps(matrix,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        OUT_MD.write_text(markdown(matrix),encoding='utf-8')

if __name__=='__main__':
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
