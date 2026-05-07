# Пояснение решений



## Почему compose именно такой





Это compose зрелого MVP:

минимальный
безопасный
расширяемый
production-friendly





1. ### Только один сервис app



По требованию проекта сейчас:

* FastAPI приложение
* внешняя LLM API
* локальная knowledge base



Значит Redis / PostgreSQL / Chroma как отдельные сервисы пока не нужны.

Это правильно для MVP.





2. ### Build из Dockerfile



build:
context: .
dockerfile: Dockerfile



Позволяет:

* локально собирать
* CI/CD использовать тот же контейнер
* единый runtime





3. ### Проброс порта 8000



8000:8000

Стандартно для FastAPI / Uvicorn.





4. ### .env подключение



env\_file: .env



Это лучше чем хардкод переменных в compose.

Позволяет:

* dev/prod окружения
* безопасность
* удобно менять LLM provider





5. ### Монтирование knowledge base read-only



в yaml: ./knowledge\_base:/app/knowledge\_base:ro



#### Почему важно:



**read-only режим:**

* контейнер не может портить документы
* безопаснее
* predictable runtime



**volume:**

* можно обновлять базу знаний без rebuild image
* Очень хорошее решение для RAG MVP.





6. ### Healthcheck



в yaml: curl /health



**Подготовка к:**

* auto restart
* reverse proxy monitoring
* orchestration
* CI smoke checks





### 7\. Restart policy



в yaml: unless-stopped



Хороший дефолт для MVP подобного production режима.



Контейнер сам поднимется после:

* reboot VPS
* crash процесса
* daemon restart





## Почему не добавлены лишние сервисы



Нет Redis

Пока можно in-memory session storage.



Нет Postgres

Пока не нужен.



Нет nginx

Пока не нужен.



Нет monitoring stack

Слишком рано для MVP.





## Недопущенные ошибки:



\-- volume rw для knowledge base

Контейнер случайно портит документы.



\-- env vars прямо в compose

Непереносимо.



\-- always restart

Не всегда удобно.



\-- много лишних сервисов

Перегружает MVP.



\-- отсутствие healthcheck

Потом больно в эксплуатации.





## Как запускать



cp .env.example .env
docker compose up --build





Файл .env.example -- это шаблон конфигурации окружения, который показывает какие переменные нужны приложению, какие значения ожидаются и что можно настраивать без изменения кода.

