# Шаблон: echo в файл --> curl читает файл --> нет проблем с кодировкой

echo '{"session_id":"t1","message":"Какая стипендия?"}' > p.json
curl -s -X POST http://localhost:8000/chat -H "Content-Type: application/json" --data-binary @p.json

echo '{"session_id":"t2","message":"Какая стипендия в Германии?"}' > p.json
curl -s -X POST http://localhost:8000/chat -H "Content-Type: application/json" --data-binary @p.json

echo '{"session_id":"t3","message":"Какая стипендия во Франции?"}' > p.json
curl -s -X POST http://localhost:8000/chat -H "Content-Type: application/json" --data-binary @p.json

echo '{"session_id":"t4","message":"Когда дедлайн?"}' > p.json
curl -s -X POST http://localhost:8000/chat -H "Content-Type: application/json" --data-binary @p.json

echo '{"session_id":"t5","message":"Есть ли стажировка в Испании?"}' > p.json
curl -s -X POST http://localhost:8000/chat -H "Content-Type: application/json" --data-binary @p.json