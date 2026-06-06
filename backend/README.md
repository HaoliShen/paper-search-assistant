# 后端（业务层）：FastAPI

## 环境

```shell
conda create -n fastapi python=3.12
pip install -r requirements.txt
```

## 数据库

本项目按实验课要求使用 MySQL。默认连接数据库 `test`，连接字符串在 `database.py` 中配置，表结构会在程序启动时自动创建。

创建数据库：

```sql
CREATE DATABASE IF NOT EXISTS test DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

如需临时覆盖连接配置，可在启动前设置 `DATABASE_URL`：

```shell
set DATABASE_URL=mysql+pymysql://root:密码@localhost:3306/test?charset=utf8mb4
```

## 启动

```shell
uvicorn main:app --port 8000
```

文档页面：http://127.0.0.1:8000/docs
