# GitHub: завершение РГЗ и получение настоящих доказательств

Работа выполняется в паре. Репозиторий создаётся **Public**, второй студент работает в том же репозитории как collaborator, а не в форке. Не публикуйте пароль, файл .env, персональные данные и тестовые ключи. Локальные проверки не заменяют прогоны GitHub Actions.

## 1. Настроить репозиторий и секрет

1. На GitHub создать пустой Public-репозиторий, например course-rgz. Не добавлять README автоматически.
2. Settings → Collaborators → Add people: пригласить второго участника; принять приглашение.
3. Settings → Secrets and variables → Actions → New repository secret. Name: POSTGRES_PASSWORD. Value: придуманный пароль, не используемый нигде ещё.
4. В README заменить OWNER/REPO (см. подсказку в конце README) на ваш логин/название. Используйте URL бейджа из раздела Actions → CI/CD → Create status badge.
5. В терминале из распакованной папки:
   ```sh
   git init -b main
   git add .
   git commit -m "Implement corporate training workflow"
   git remote add origin https://github.com/OWNER/REPO.git
   git push -u origin main
   ```
6. Дождаться успешного первого прогона Actions → CI/CD: lint, test, build, deploy. Скриншот общего прогона и лога smoke-теста. Кэш прогон main уже заполнит.

## 2. Защита ветки (раздел XI)

Settings → Rules → Rulesets → New branch ruleset; имя Protect main; Enforcement Active; Target branches → Include default branch либо Include by pattern main. Bypass list пуст. Включить Restrict deletions, Require a pull request before merging, Require status checks to pass (добавить lint, test, build), Block force pushes. Не требовать deploy на PR: он на PR пропускается. Сохранить. Сделать скриншот настроек. Если используется классический Branch protection rule, дополнительно включить Do not allow bypassing above settings. Если требуются approve, согласовывает второй студент.

## 3. Измерение производительности CI (раздел X)

Сравниваются один и тот же код приложения и одинаковые версии зависимостей, различен только workflow. Не смешивать PR и push.

- Вариант «до»: от main создать временную ветку benchmark/before. Заменить .github/workflows/pipeline.yml содержимым docs/pipeline-before.yml (последовательные lint → test → build, без pip cache). Commit, push, открыть pull request в main. После первого успешного прогона Re-run all jobs дважды; записать **Total duration** всех трёх прогонов (общее время, не сумма jobs). Не сливать PR: закрыть его.
- Вариант «после»: от main создать benchmark/after, поменять README (например уточнить описание), commit/push, открыть PR. Используется основной pipeline.yml, кэш сохранён успешным прогоном main. Три успешных прогона аналогично. Сохранить скриншоты длительности, раскрытые стадии, кэш.
- В отчёте заполнить таблицу: t1, t2, t3 каждого варианта, среднее (t1+t2+t3)/3; сокращение = (до−после)/до×100%. Не придумывать числа. Закрыть или слить только оптимизированную ветку через PR.

## 4. Проверка запрета прямых изменений и блокировки PR

- После защиты, на main сделать локальный небольшой коммит (например добавить строку в README), попытаться git push origin main. Сделать скриншот отказа. Вернуть **только свой неотправленный локальный коммит**: git reset --hard origin/main (предварительно убедиться, что нет нужных локальных правок).
- Создать ветку proof/failing-test от main. В tests/test_api.py добавить отдельный тест:
   ```python
   def test_proof():
       assert False
   ```
   Commit, push и PR. Ожидать красный test, запрет Merge. Снять скриншот.
- В той же ветке удалить test_proof, commit, push. Ожидать зелёные lint/test/build; при необходимости второй студент одобряет PR. Сделать скриншот доступности Merge, затем выполнить Merge.
- В Actions открыть новый прогон на main: deploy должен поднять compose, дождаться /health и создать/отправить заявку (Smoke OK). Скриншоты общего прогона и шага smoke.
- На защите показывать ссылку PR и истории Actions. В отчёте заполнить ссылку на репозиторий и результаты измерений, добавить перечисленные скриншоты в пределах 10 страниц (например в виде коллажа из читаемых фрагментов), не заменять их постановочными изображениями.

Прямой пуш до настройки защиты (первичная публикация) разрешён. Все изменения после защиты — только через pull request.
