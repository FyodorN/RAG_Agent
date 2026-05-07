## Пояснение ключевых решений



1. ### Multi-stage build использован правильно

Используются стадии:

* base
* builder
* runtime



#### Зачем:



* builder



Содержит временные build tools:

* gcc
* build-essential
* hatch



* runtime

Только запуск приложения.





#### Результат:

* меньше размер финального образа
* чище security surface
* быстрее deploy





2. ### Выбран python:3.12-slim-bookworm





## Почему:



На 2026 это один из лучших вариантов для продакшена:



* стабилен
* slim image
* Debian ecosystem
* хорошая совместимость wheels



Избежал Alpine, потому что:



* проблемы с manylinux wheels
* долгие сборки
* больше боли с AI пакетами





3. ### Максимальное кеширование слоёв



Сначала копируется:

&#x09;pyproject.toml
	README.md



И только потом код.



#### Что это даёт:



Если менять Python код -- зависимости не пересобираются.

Это ускоряет build в разы.





4. ### Non-root пользователь



Создан: appuser



#### Почему важно:



* безопасность контейнера
* best practice production
* меньше рисков при компрометации





5. ### Healthcheck-ready структура



Dockerfile ожидает endpoint:

&#x09;/health



Проверка: curl http://127.0.0.1:8000/health



Это подготовка под:

* docker compose restart
* kubernetes probes
* load balancer checks





6. ### Разделение code vs data



Копируется отдельно:

* app/
* knowledge\_base/
* scripts/



Это удобно для:

* обновления knowledge base
* volume mounts
* reindex jobs





7. ### Продовый запуск uvicorn workers=2



Для MVP разумный старт:

&#x09;--workers 2



Если 1 CPU -- можно снизить.

Если highload -- перейти на Gunicorn/UvicornWorker или orchestration layer.





### Dev vs Prod



* Для dev лучше запускать через compose volume mount:

uvicorn --reload


* Для prod: как в Dockerfile.





### Недопущенные ошибки:



1. Использовать root



1. COPY . . до установки зависимостей

Убивает кеш.



3. Alpine image



4\. Оставить build-essential в runtime

Раздувает образ.



5. Без healthcheck

Потом проблемы в оркестрации.



6. pip cache внутри image

Лишние сотни MB.



7. Один giant stage

Медленно и грязно.

