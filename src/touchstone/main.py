import socket
from time import sleep, sleep_ms

import network
from machine import SPI, Pin
from reader import MFRC522 as Reader

READER_SPI_SCK = 18
READER_SPI_RX = 16
READER_SPI_TX = 19
READERS_RST = 21
READERS_CS = [2, 3, 4]

NIC_IFCONFIG = ("192.168.10.2", "255.255.255.0", "192.168.10.1", "192.168.10.1")
NETWORK_SPI_SCK = -1
NETWORK_SPI_MOSI = -1
NETWORK_SPI_MISO = -1
NETWORK_SPI_BAUDRATE = 2_000_000
NETWORK_SPI_CS = -1
NETWORK_SPI_RST = -1


def main():
    print("awake")
    light = Pin("LED", Pin.OUT)
    light.on()
    print("light on")

    # nic_spi = SPI(
    #     1,
    #     baudrate=NETWORK_SPI_BAUDRATE,
    #     sck=Pin(NETWORK_SPI_SCK),
    #     mosi=Pin(NETWORK_SPI_MOSI),
    #     miso=Pin(NETWORK_SPI_MISO),
    # )

    # nic = network.WIZNET5K()
    # nic.active(True)
    # nic.ifconfig(NIC_IFCONFIG)
    # print("nic active")

    # sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # print("sock ready")

    readers_rst = Pin(READERS_RST, Pin.OUT, value=0)
    sleep_ms(10)
    readers_rst.value(1)
    sleep_ms(10)
    print("readers spi rst")

    readers = [
        Reader(
            sck=READER_SPI_SCK,
            mosi=READER_SPI_TX,
            miso=READER_SPI_RX,
            cs=cs,
            spi_id=0,
        )
        for cs in READERS_CS
    ]

    for i, reader in enumerate(readers):
        print(f"reader {i}, version: {hex(reader.get_version())}")

    print("ready")
    while True:
        for i, reader in enumerate(readers):
            reader.antenna_on()
            status, uid = reader.read_uid()
            reader.antenna_off()

            if status == Reader.OK:
                print(i, uid)
        sleep(0.2)

#     sock.sendto(
#         b'{"reader":0,"tag":"04A1B2C3"}',
#         ("192.168.10.1", 7000)
#     )

    print("exit")

main()
