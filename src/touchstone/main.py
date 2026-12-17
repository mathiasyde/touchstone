import socket
from time import sleep, sleep_ms

import network
from machine import SPI, Pin
from reader import MFRC522 as Reader

READER_SPI_SCK = 10
READER_SPI_RX = 12
READER_SPI_TX = 11
READERS_RST = 1
READERS_CS = [7, 8, 9]

NIC_IFCONFIG = (
    "192.168.10.2", # ip address
    "255.255.255.0", # subnet mask
    "192.168.10.1", # gateway
    "192.168.10.1" # DNS
)


NETWORK_SPI_SCK = 18
NETWORK_SPI_MOSI = 19
NETWORK_SPI_MISO = 16
NETWORK_SPI_BAUDRATE = 2_000_000
NETWORK_SPI_CS = 17
NETWORK_SPI_RST = 15

NETWORK_DESTINATION = ("192.168.10.1", 7000)


def main():
    print("awake")
    light = Pin("LED", Pin.OUT)
    light.on()

    nic_spi = SPI(
        0,
        baudrate=NETWORK_SPI_BAUDRATE,
        sck=Pin(NETWORK_SPI_SCK),
        mosi=Pin(NETWORK_SPI_MOSI),
        miso=Pin(NETWORK_SPI_MISO),
    )

    nic = network.WIZNET5K(
        nic_spi,
        Pin(NETWORK_SPI_CS),
        Pin(NETWORK_SPI_RST)
    )

    nic.active(True)
    nic.ifconfig(NIC_IFCONFIG)
    print("nic active")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    print("sock ready")

    readers_rst = Pin(READERS_RST, Pin.OUT, value=0)
    sleep_ms(10)
    readers_rst.value(1)
    sleep_ms(10)

    readers = [
        Reader(
            sck=READER_SPI_SCK,
            mosi=READER_SPI_TX,
            miso=READER_SPI_RX,
            cs=cs,
            spi_id=1,
        )
        for cs in READERS_CS
    ]

    for i, reader in enumerate(readers):
        print(f"reader {i}, version: {hex(reader.get_version())}")

    # wait for ethernet connection
    while not nic.isconnected():
        light.toggle()
        sleep_ms(800)

    light.on()
    print("ethernet ready")
    print("nic ifconfig:", nic.ifconfig())

    print("ready")
    running = True
    while running:
        running = nic.isconnected()

        for i, reader in enumerate(readers):
            reader.antenna_on()
            status, uid = reader.read_uid()
            reader.antenna_off()

            if status == Reader.OK:
                # payload = f'{{"reader":{i},"tag":"{bytes(uid).hex().upper()}"}}'.encode()
                payload = f"{i}:{bytes(uid).hex()}".encode()
                sock.sendto(payload, NETWORK_DESTINATION)

        sleep_ms(200)

    light.off()
    print("exit")

main()
