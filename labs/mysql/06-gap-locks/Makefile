COMPOSE = docker compose -p lab-mysql -f ../_env/compose.yaml -f compose.yaml
MYSQL = $(COMPOSE) exec -T mysql mysql --protocol=socket -uroot --batch --raw

.PHONY: up seed run reset down

up:
	$(COMPOSE) up -d --wait --wait-timeout 150
	enabled="$$($(MYSQL) --skip-column-names -e 'SELECT @@performance_schema')" && printf 'performance_schema=%s\n' "$$enabled" && test "$$enabled" = 1
	$(MYSQL) -e "SELECT @@server_uuid AS server_uuid; SELECT COUNT(*) AS existing_lab_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_06';"

seed:
	$(MYSQL) --verbose < seed.sql

run:
	python3 gap_locks.py $(MYSQL)

reset:
	$(MYSQL) -e "DROP DATABASE IF EXISTS lab_mysql_06; SELECT COUNT(*) AS remaining_schema FROM information_schema.schemata WHERE schema_name = 'lab_mysql_06'; SELECT @@server_uuid AS server_uuid;"

down:
	$(COMPOSE) down -v
