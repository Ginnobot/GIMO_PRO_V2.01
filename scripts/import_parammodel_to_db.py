#!/usr/bin/env python3
"""
将 docs/design/parammodel.json 导入到参数协议数据库

用法:
  cd 项目根目录
  python scripts/import_parammodel_to_db.py

需要: .env 中配置 DATABASE_URL，或通过环境变量
"""

import asyncio
import sys
from pathlib import Path

# 将项目根目录加入路径
_root = Path(__file__).parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import json


def main():
    root = Path(__file__).parent.parent
    parammodel_path = root / "docs" / "design" / "parammodel.json"

    if not parammodel_path.exists():
        print(f"错误: 未找到 {parammodel_path}")
        sys.exit(1)

    with open(parammodel_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    solution = data.get("solution", "未知版本")
    param_models = data.get("paramModels", [])
    description = data.get("description", "参数标准库")

    async def do_import():
        from app.core.database import init_db, db_manager
        from app.modules.param_protocol.service import param_protocol_service

        await init_db()
        try:
            pid = await param_protocol_service.import_from_json(json.dumps({
                "solution": solution,
                "description": description,
                "paramModels": param_models,
            }))
            print(f"已导入参数协议: {solution} -> id={pid}, 参数数={len(param_models)}")
        finally:
            await db_manager.close()

    asyncio.run(do_import())


if __name__ == "__main__":
    main()
