PYTHON ?= python3

.PHONY: test status play hooks uninstall-hooks

test:
	$(PYTHON) -m unittest discover -s tests -v

status:
	./tama status

play:
	./tama play

hooks:
	./tama install-hooks --repo .

uninstall-hooks:
	./tama uninstall-hooks --repo .
