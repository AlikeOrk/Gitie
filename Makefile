PYTHON ?= python3

.PHONY: test status play hooks uninstall-hooks

test:
	$(PYTHON) -m unittest discover -s tests -v

status:
	./gitie status

play:
	./gitie play

hooks:
	./gitie install-hooks --repo .

uninstall-hooks:
	./gitie uninstall-hooks --repo .
