import asyncio
from app.services.auth_service import create_user, authenticate_user
from app.models.user import UserCreate

async def test():
    try:
        pwd = 'secret1234'
        print('pwd len', len(pwd), repr(pwd))
        u = await create_user(UserCreate(email='debug@test.com', password=pwd))
        print('created', u)
    except Exception as e:
        import traceback; traceback.print_exc()

    try:
        user = await authenticate_user('debug@test.com', 'secret1234')
        print('authenticated', user)
    except Exception as e:
        import traceback; traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test())
