COMPOSE = docker compose -p lab-mysql -f ../_env/compose.yaml
MYSQL = $(COMPOSE) exec -T mysql mysql --protocol=socket -uroot --batch --raw --verbose

.PHONY: up seed run reset down

up:
	$(COMPOSE) up -d --wait --wait-timeout 150

seed:
	$(MYSQL) < seed.sql

run:
	python3 sample.py

reset:
	$(MYSQL) -e "DROP DATABASE IF EXISTS lab_mysql_03; SELECT COUNT(*) AS remaining_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_03'; SELECT @@server_uuid AS server_uuid;"

down:
	$(COMPOSE) down -v
