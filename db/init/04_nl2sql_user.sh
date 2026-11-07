#!/bin/bash
# Docker MySQL entrypoint가 source한다. 변수는 .env/compose에서 주입.
set -e
if [[ ! "$MYSQL_DATABASE" =~ ^[A-Za-z0-9_]+$ ]]; then
  echo 'MYSQL_DATABASE must contain only letters, digits, underscores' >&2
  exit 1
fi
nl_password=${NL2SQL_DB_PASSWORD:-nl2sqlpw}
nl_user=${NL2SQL_DB_USER:-nl2sql_ro}
if [[ ! "$nl_user" =~ ^[A-Za-z0-9_]+$ ]]; then
  echo 'Invalid NL2SQL_DB_USER' >&2
  exit 1
fi
nl_password=${nl_password//\'/\'\'}
nl_mysql=(mysql --protocol=socket -uroot "$MYSQL_DATABASE")
if [[ -n "${MYSQL_HOST:-}" ]]; then
  nl_mysql=(mysql --protocol=tcp -h "$MYSQL_HOST" -P "${MYSQL_TCP_PORT:-3306}" -uroot "$MYSQL_DATABASE")
fi
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" "${nl_mysql[@]}" <<SQL
SET SESSION sql_mode='NO_BACKSLASH_ESCAPES';
CREATE USER '$nl_user'@'%' IDENTIFIED BY '$nl_password';
GRANT SELECT ON \`$MYSQL_DATABASE\`.public_beans TO '$nl_user'@'%';
GRANT SELECT ON \`$MYSQL_DATABASE\`.public_recipes TO '$nl_user'@'%';
GRANT SELECT ON \`$MYSQL_DATABASE\`.public_compositions TO '$nl_user'@'%';
GRANT SELECT ON \`$MYSQL_DATABASE\`.report_orders TO '$nl_user'@'%';
GRANT SELECT ON \`$MYSQL_DATABASE\`.report_order_beans TO '$nl_user'@'%';
SQL
