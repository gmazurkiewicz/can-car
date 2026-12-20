# Out-of-tree build of the mainline vcan and can-isotp modules, which the
# Arduino UNO Q kernel does not build (CONFIG_CAN_VCAN, CONFIG_CAN_ISOTP unset).
obj-m += vcan.o
obj-m += can-isotp.o
can-isotp-y := isotp.o

KDIR ?= /lib/modules/$(shell uname -r)/build

all:
	$(MAKE) -C $(KDIR) M=$(CURDIR) modules

clean:
	$(MAKE) -C $(KDIR) M=$(CURDIR) clean
