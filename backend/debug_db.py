import asyncio
from app.db.db_client import db

async def test():
    try:
        res = await db.users.insert_one({'test':'ok'})
        print('inserted', res.inserted_id)
    except Exception as e:
        import traceback; traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test())
