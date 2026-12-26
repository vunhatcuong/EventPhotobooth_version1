from core.config import password_hash
import hmac
import logging
import secrets
import threading
import time
from concurrent.futures import Future, TimeoutError
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import SecretStr, BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

STATIC = Path(__file__).parent/'static'


class Login(BaseModel):
    username: str
    password: SecretStr


def create_app(controller):
    app = FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['localhost','127.0.0.1','testserver'])
    sessions = {}
    lock = threading.Lock()

    @app.middleware('http')
    async def protect(request, call_next):
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['Content-Security-Policy']="default-src 'self'; frame-ancestors 'none'"
        response.headers['X-Content-Type-Options']='nosniff'
        return response

    @app.post('/login')
    def login(body:Login, request:Request):
        if request.headers.get('x-admin')!='local':
            raise HTTPException(403)
        cfg = controller.cfg.admin
        actual = password_hash(body.password.get_secret_value(),cfg.password.split('$')[1])
        if not hmac.compare_digest(cfg.password,actual) or not hmac.compare_digest(
                cfg.username.encode(),body.username.encode()):
            raise HTTPException(401)
        from fastapi.responses import JSONResponse
        key=secrets.token_urlsafe()
        csrf=secrets.token_urlsafe()
        with lock:
            for token in list(sessions):
                if sessions[token][0]<time.monotonic():
                    del sessions[token]
            sessions[key]=(time.monotonic()+1800,csrf)
        result=JSONResponse({'csrf':csrf})
        result.set_cookie('admin',key,httponly=True,samesite='strict',max_age=1800)
        return result

    def check(request, write=False):
        with lock:
            expiry,csrf=sessions.get(request.cookies.get('admin'),(0,''))
        if expiry<time.monotonic():
            raise HTTPException(401)
        if write and not hmac.compare_digest(request.headers.get('x-csrf',''),csrf):
            raise HTTPException(403)

    def command(op,data):
        future=Future()
        controller.admin_request.emit(op,data,future)
        try:
            return future.result(timeout=30)
        except TimeoutError:
            future.cancel()
            raise HTTPException(504,'Check status before repeating')
        except Exception:
            raise HTTPException(409,'Busy or invalid request')

    @app.get('/api')
    def dashboard(request:Request):
        check(request)
        return command('dashboard',{})

    @app.get('/photo/{sid}/{index}')
    def photo(sid:str,index:int,request:Request):
        check(request)
        return FileResponse(command('photo',dict(sid=sid,index=index)),media_type='image/jpeg')

    @app.post('/api/{op}')
    def change(op:str,body:dict,request:Request):
        check(request,True)
        if op not in ('retry','reprint','config','clear_event'):
            raise HTTPException(404)
        return command(op,body)

    app.mount('/',StaticFiles(directory=STATIC,html=True))
    return app


def start(controller):
    cfg=controller.cfg.admin
    if not cfg.enabled:
        return None
    server=uvicorn.Server(uvicorn.Config(create_app(controller),host=cfg.host,
                         port=cfg.port,log_config=None,access_log=False))
    def serve():
        try:
            server.run()
        except (Exception,SystemExit):
            logging.exception('Admin unavailable')
    threading.Thread(target=serve,daemon=True).start()
    return server
