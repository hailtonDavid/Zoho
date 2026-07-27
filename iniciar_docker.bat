@echo off
echo =================================================
echo  ZeptoMail Market Intelligence v3.0 - Docker
echo =================================================
echo.
if not exist .env (
    copy .env.example .env >nul
    echo Arquivo .env criado. Informe BRAVE_SEARCH_API_KEY antes de buscas sem site.
)
docker compose up --build -d
echo.
echo Sistema: http://localhost:5000
echo Logs: docker compose logs -f web
echo.
pause
