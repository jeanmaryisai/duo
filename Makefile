.PHONY: install migrate run test lint

install:
	pip install -r requirements.txt

migrate:
	python manage.py makemigrations && python manage.py migrate

run:
	python -m daphne -b 0.0.0.0 -p 8000 config.asgi:application

test:
	pytest -q

lint:
	python -m compileall -q apps config
