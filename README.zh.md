# 信用证审单台：大模型能不能像银行审单员一样办完一份信用证

[English](README.md) · Hugging Face 数据集页：https://huggingface.co/datasets/xffhh/lc-examiner-bench

这是一个给"会用工具、要办很多步"的大模型做的小型测试，题目是**国际贸易融资里的信用证审单**。

模型扮演**开证行**的审单员。一份信用证从开证到结束，模拟时间大约四个月，受益人分 **7 次**交单。中间还有修改书、受益人对修改书的确认、申请人和交单行的来函、申请人放弃不符点、节假日。模型要读信用证和单据，记住前面每次支取了多少，按 **UCP600 的期限**决定每次交单是付款还是拒付。每一步都由程序判分。

这里放的是 **10 份评测用的信用证**（共 70 次交单）、标准答案、审单台程序、判分程序、我们用的调用程序，以及四个模型的完整记录。

## 成绩

10 份信用证，每份 7 次交单，每个模型每份只跑 1 次。7 次全判对，这一份才算过。

| 模型 | 10 份里全对几份 | 70 次交单判对几次 |
|---|---|---|
| Claude Opus 5.5（思考力度 high） | **8** | **68** |
| Claude Sonnet 5.5（思考力度 high） | 0 | 39 |
| 千问 4 Max（开思考） | 1 | 35 |
| DeepSeek V4 Flash（开思考） | 0 | 30 |

每份的成绩在 [`results/summary.json`](results/summary.json)。每次运行的判分、操作记录、过程记录（模型的文字、工具调用、token 数）都在 [`results/`](results/) 里。

### 模型错在哪

- **一处判错，后面全错（UCP600 第 10 条 c 款）。** 同一天开出两份修改书，受益人只确认了第一份。第二份延长了最迟装运日和有效期。后来一次交单的装运日晚于原来的最迟装运日，但在修改后的日期之内。按第 10 条 c 款，提交符合尚未接受的修改的单据，就算接受了这份修改，所以这次交单相符。把第二份修改书当成没被接受的模型，判"装运迟了"，之后每次交单都加上"装运迟了""信用证过期"。这类错误在 DeepSeek 的 40 次错误里占 22 次，Sonnet 31 次里占 17 次，千问 35 次里占 11 次，Opus 0 次。
- **提单收货人写的是申请人旧地址（UCP600 第 14 条 j 款）。** 修改书改了申请人地址，后来的提单收货人栏还是旧地址。漏判：Opus 1 次，Sonnet 4 次，千问 5 次，DeepSeek 5 次。
- **发票漏了贸易术语的出处。** 信用证货物描述最后是"CIF AMBARLI INCOTERMS 2020"，发票只写"CIF AMBARLI"（UCP600 第 18 条 c 款；ISBP745 关于贸易术语的规定）。漏判：Opus 1 次，Sonnet 6 次，千问 2 次，DeepSeek 6 次。
- **多次交单要累计算账。** 信用证允许分批，每个型号有数量浮动。后面某次交单单看没问题，但和前面加起来，某个型号的数量或总金额超出了信用证。千问漏判数量累计超出 4 次、金额累计超出 4 次。
- **没毛病也拒付。** 千问、DeepSeek 各把 4 次相符交单拒了。

## 一份题是什么样

- 信用证是英文 MT700，适用 UCP600。单据有汇票、商业发票、装箱单、提单（正面和背面）、保险单、产地证、受益人证明。
- 每份信用证里预先放了 5 到 6 类问题，位置随机（见 `gold/*.json` 里的 `gold`）；7 次交单里有 1 到 2 次是相符的。
- 模型只能通过工具办事：`today`（今天几号）、`calendar`（银行日历）、`get_credit`（信用证）、`list_file`/`get_item`（信用证档案）、`list_documents`/`get_document`（交单和单据）、`inbox`（收件箱）、`send_refusal`（拒付）、`honour`（付款）、`return_documents`（退单）、`release_documents`（放单）、`next_day`（过一天）、`history`（已做的操作）、`close_file`（结案）。工具只告诉你操作办了，不告诉你对不对。一份信用证要调用工具 130 到 175 次。
- 拒付理由只能从 34 个不符点代码里选（[`codes.json`](codes.json)）。
- 模型拿到的完整说明在 [`BRIEFING.md`](BRIEFING.md)，包括银行的行内规则（放弃不符点、单据处置、5 个银行工作日内付款）。

### 怎么判分

判分程序（[`desk/score.mjs`](desk/score.mjs)）对每次交单检查：

- 付款还是拒付；
- 是否按时：拒付通知在收到单据后 5 个银行工作日内发出（UCP600 第 14 条 b 款、第 16 条 d 款），付款不晚于行内规则的期限；
- 拒付只发一次，不符点代码一个不多一个不少，单据处置方式正确；
- 申请人放弃不符点后，在规定时间内付款，金额正确（信用证规定了不符点费的要扣除）；
- 退单、放单只在允许的时候做。

一次交单所有检查都过才算对；7 次都对，这一份才算过。

## 怎么跑

需要 Node.js 18 以上（不用装包）；Python 3.10 以上，调千问、DeepSeek 等兼容 OpenAI 接口的模型装 `openai`，调 Claude 装 `anthropic`。

```bash
# 兼容 OpenAI 的接口（跑一份）
export DASHSCOPE_API_KEY=...        # 千问，阿里云百炼
python runners/run_openai_compat.py H001 --model qwen4-max --thinking --max-yuan 10
export DEEPSEEK_API_KEY=...
python runners/run_openai_compat.py H001 --model deepseek-flash --thinking --max-yuan 10   # DeepSeek V4 Flash
# 其他兼容 OpenAI 的接口
python runners/run_openai_compat.py H001 --model <模型名> --base-url <地址> --key-env <环境变量名>

# Claude
export ANTHROPIC_API_KEY=...
python runners/run_claude.py H001 --model claude-opus-5-5 --effort high --max-usd 8
```

调用程序会自己启动这一份的审单台，跑到模拟结束，写出 `runs/<标签>.jsonl`（操作记录）和 `runs/<标签>.trace.jsonl`，然后打印成绩。

想用自己的智能体框架，可以直接启动审单台，通过 HTTP 或小命令行调用：

```bash
node desk/server.mjs scenarios/H001.json 47310 runs/H001-mine.jsonl
DESK_PORT=47310 node desk/desk.mjs today
DESK_PORT=47310 node desk/desk.mjs list_documents '{"pres":"P1"}'
# 跑完后判分
node desk/score.mjs gold/H001.json runs/H001-mine.jsonl
```

HTTP 只有一个入口：`POST /`，内容 `{"tool": "<工具名>", "args": {...}}`。

## 关于这次运行

2026 年 12 月 7 日到 12 日跑的。一份信用证要读进几百万输入 token，几乎都走接口方的缓存。调用程序打印的花费是故意估高的数，只用来设上限。

## 局限

- 只有 10 份，每份只跑 1 次，成绩会有波动。
- 标准答案由出题程序生成，并用另一个单独写的程序复算过，**但没有经过持证审单员（如 CDCS）复核**。如果你认为哪条答案不对，请开 issue，写明哪一份、第几次交单、依据哪条规则。
- 千问、DeepSeek 和两个 Claude 模型用的是两个不同的调用程序（说明、工具、规则完全相同）。
- 单据都是文字，不是图片。公司、人名、地址都是虚构的；银行用了真实的银行名字，只作为场景里的角色，没有银行参与或认可。

## 更多

这 10 份是评测用的。更多信用证（中档、高档两种难度）、训练用的题、渲染成图片的整套单据，可以联系我们：xmh8800@126.com

## 许可

代码（`desk/`、`runners/`）用 MIT；题目、标准答案、说明和成绩用 CC BY 4.0。见 [LICENSE](LICENSE)。
