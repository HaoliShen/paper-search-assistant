# Paper Search Assistant / 论文检索问答系统

Paper Search Assistant is a three-layer academic paper management and retrieval-augmented question answering system. It supports user authentication, role-based administration, PDF/DOCX/arXiv paper import, paper library browsing, semantic paper recommendation, full-text evidence retrieval, and LLM-based answers grounded in the local paper library.

论文检索问答系统是一个三层架构的学术论文管理与检索增强问答系统。系统支持用户登录注册、管理员权限管理、PDF/DOCX/arXiv 论文导入、论文库浏览、语义论文推荐、全文证据检索，以及基于本地论文库上下文的 LLM 问答。

## Features / 功能特性

- User system: registration, login, JWT authentication, normal user and administrator roles.
- Admin management: administrators can add, disable, enable, and delete user accounts.
- Paper library: upload PDF/DOCX files, import arXiv or remote document links, browse paper metadata and extracted chunks.
- Permission control: normal users can upload and read papers; only administrators can delete papers.
- Retrieval assistant: ask natural-language questions and receive paper-grounded answers.
- Recommendation panel: display ranked papers, abstracts, source links, and original document entry points.
- Retrieval algorithm: paper-level dense recall, paper-level rerank, full-text chunk dense recall, and paper-level RRF fusion.
- Streaming response: model output is displayed progressively, with immediate flush after completion.

- 用户系统：支持注册、登录、JWT 鉴权、普通用户与管理员用户区分。
- 管理员功能：管理员可以添加、禁用、启用和删除用户账户。
- 论文库：支持上传 PDF/DOCX，导入 arXiv 或远程文档链接，浏览论文 metadata 和正文 chunk。
- 权限控制：普通用户可以上传和阅读论文；只有管理员可以删除论文。
- 检索助手：用户可以用自然语言提问，并获得基于论文证据的回答。
- 推荐栏：展示排序后的论文、摘要、来源链接和原文入口。
- 检索算法：论文级 dense recall、论文级 rerank、全文 chunk dense recall 和论文级 RRF 融合。
- 流式回答：模型输出逐步展示，模型完成后立即呈现剩余内容。

## Architecture / 系统架构

```text
frontend/       Vue 3 + Element Plus user interface
backend/        FastAPI business backend, MySQL access, authentication, paper import
backend_algo/   FastAPI algorithm backend, Chroma index, embedding, rerank, LLM calls
docs/           Development report and user manual
```

```text
Vue 前端
  -> FastAPI 业务后端
      -> MySQL: users, papers, paper_chunks
      -> backend/paper_library: uploaded original documents
      -> FastAPI 算法后端
          -> Chroma persistent vector index
          -> Embedding / Rerank / LLM API
```

MySQL is the authoritative business database. Chroma is a rebuildable retrieval index used for semantic search. The repository does not include runtime business papers, vector indexes, dependency directories, or experiment datasets.

MySQL 是业务主数据库，保存用户、论文、正文 chunk 和文件路径等权威数据。Chroma 是可重建的语义检索索引，用于向量召回。当前提交不包含运行时业务论文、向量库、依赖目录或实验数据集。

## Repository Contents / 仓库内容

```text
backend/        Business backend source code and Python dependencies
backend_algo/   Algorithm backend source code and Python dependencies
frontend/       Vue frontend source code and npm dependencies manifest
docs/           Project development document, running manual, and figures
README.md       This bilingual project overview
LICENSE         MIT open-source license
.gitignore      Runtime data and dependency ignore rules
```

```text
backend/        业务后端源码和 Python 依赖说明
backend_algo/   算法后端源码和 Python 依赖说明
frontend/       Vue 前端源码和 npm 依赖清单
docs/           项目开发文档、项目运行手册和图表
README.md       当前中英双语项目说明
LICENSE         MIT 开源许可证
.gitignore      运行数据和依赖目录忽略规则
```

## Requirements / 环境要求

- Python 3.12 is recommended.
- Node.js and npm are required for the frontend.
- MySQL is required for business data.
- A compatible LLM service is required for full embedding, rerank, and generation features.

- 推荐使用 Python 3.12。
- 前端需要 Node.js 和 npm。
- 业务数据需要 MySQL。
- 完整的 embedding、rerank 和生成能力需要兼容 OpenAI API 格式的模型服务。

Create the MySQL database:

创建 MySQL 数据库：

```sql
CREATE DATABASE IF NOT EXISTS test DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Optional environment variables:

可选环境变量：

```powershell
$env:DATABASE_URL="mysql+pymysql://root:password@localhost:3306/test?charset=utf8mb4"
$env:LLM_API_KEY="your_api_key"
$env:LLM_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
$env:LLM_MODEL="deepseek-v3.2"
$env:EMBEDDING_MODEL="text-embedding-v4"
$env:RERANK_MODEL="qwen3-rerank"
```

If `DATABASE_URL` is not set, the backend uses the default connection string in `backend/database.py`. For a new environment, setting `DATABASE_URL` explicitly is recommended.

如果未设置 `DATABASE_URL`，业务后端会使用 `backend/database.py` 中的默认连接串。在新环境中，建议显式设置 `DATABASE_URL`。

## Running Locally / 本地运行

Start the business backend:

启动业务后端：

```powershell
cd backend
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

API documentation:

接口文档：

```text
http://127.0.0.1:8000/docs
```

Start the algorithm backend:

启动算法后端：

```powershell
cd backend_algo
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8001
```

API documentation:

接口文档：

```text
http://127.0.0.1:8001/docs
```

Start the frontend:

启动前端：

```powershell
cd frontend
npm install
npm run dev
```

Open the application:

打开系统：

```text
http://127.0.0.1:5173
```

The frontend proxies `/api/*` requests to the business backend at `http://127.0.0.1:8000`.

前端会将 `/api/*` 请求代理到业务后端 `http://127.0.0.1:8000`。

## User Roles / 用户权限

The system supports normal users and administrator users. Administrator login and registration require an administrator key:

系统区分普通用户和管理员用户。管理员登录和注册需要管理员密钥：

```text
1234
```

Normal users can upload papers, browse the paper library, and use the search assistant. Administrators can additionally manage users and delete papers. Paper deletion synchronizes MySQL records, local files, and Chroma vector entries.

普通用户可以上传论文、浏览论文库并使用论文搜索助手。管理员额外拥有用户管理和论文删除权限。删除论文时，系统会同步删除 MySQL 记录、本地文件和 Chroma 向量索引。

## Documents / 项目文档

Detailed design, database schema, retrieval algorithm, ablation results, and usage instructions are available in `docs/`.

详细的系统设计、数据库结构、检索算法、消融实验结果和使用说明见 `docs/`。

Main documents:

主要文档：

```text
docs/项目开发文档.md
docs/项目开发文档.pdf
docs/项目运行手册.md
docs/项目运行手册.pdf
```

## Notes / 说明

- Runtime data is intentionally excluded from this repository.
- Uploaded papers are generated under `backend/paper_library/` during use.
- Chroma vector indexes are generated under `backend_algo/data_vector_db/` during use.
- Frontend dependencies and build output are excluded; run `npm install` and `npm run build` locally when needed.
- The project can still start without an API key, but embedding, rerank, and LLM generation require a valid model API key for full functionality.

- 本仓库有意排除了运行时数据。
- 上传论文会在运行时生成到 `backend/paper_library/`。
- Chroma 向量索引会在运行时生成到 `backend_algo/data_vector_db/`。
- 前端依赖和构建产物未提交，需要本地执行 `npm install` 和 `npm run build`。
- 项目在没有 API key 时仍可启动，但完整的 embedding、rerank 和 LLM 生成功能需要有效模型 API key。
