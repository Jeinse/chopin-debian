.PHONY: check prepare kernel rootfs
check:
	./scripts/check.sh
prepare:
	./scripts/prepare.sh
kernel:
	./scripts/kernel.sh
rootfs:
	./scripts/rootfs.sh
