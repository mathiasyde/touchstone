from machine import Pin, SPI
from time import sleep_ms


class MFRC522:
    """
    MicroPython driver for the MFRC522 RFID reader.

    Currently supports:
    - ISO 14443A tag detection
    - 4-byte UID anti-collision

    Designed for Raspberry Pi Pico.
    """

    # Status codes
    OK = 0
    NO_TAG = 1
    ERROR = 2

    # PICC commands
    REQIDL = 0x26
    REQALL = 0x52

    PICC_ANTICOLL1 = 0x93

    # PCD commands
    IDLE = 0x00
    TRANSCEIVE = 0x0C
    SOFT_RESET = 0x0F

    # Register addresses
    COMMAND_REG = 0x01
    COM_IEN_REG = 0x02
    COM_IRQ_REG = 0x04
    ERROR_REG = 0x06
    FIFO_DATA_REG = 0x09
    FIFO_LEVEL_REG = 0x0A
    CONTROL_REG = 0x0C
    BIT_FRAMING_REG = 0x0D

    TX_CONTROL_REG = 0x14
    TX_ASK_REG = 0x15

    MODE_REG = 0x11
    TMODE_REG = 0x2A
    TPRESCALER_REG = 0x2B
    TRELOAD_REG_H = 0x2C
    TRELOAD_REG_L = 0x2D

    VERSION_REG = 0x37

    def __init__(
        self,
        sck,
        mosi,
        miso,
        cs,
        spi_id=0,
        baudrate=1_000_000,
    ):
        self.sck = Pin(sck)
        self.mosi = Pin(mosi)
        self.miso = Pin(miso)
        self.cs = Pin(cs, Pin.OUT, value=1)

        self.spi = SPI(
            spi_id,
            baudrate=baudrate,
            sck=self.sck,
            mosi=self.mosi,
            miso=self.miso
        )

        self.init_reader()

    # ------------------------------------------------------------------
    # SPI / REGISTER ACCESS
    # ------------------------------------------------------------------

    def read_register(self, register):
        address = ((register << 1) & 0x7E) | 0x80

        self.cs.value(0)
        self.spi.write(bytes([address]))
        value = self.spi.read(1)[0]
        self.cs.value(1)

        return value

    def write_register(self, register, value):
        address = (register << 1) & 0x7E

        self.cs.value(0)
        self.spi.write(bytes([address, value & 0xFF]))
        self.cs.value(1)

    def set_bits(self, register, mask):
        value = self.read_register(register)
        self.write_register(register, value | mask)

    def clear_bits(self, register, mask):
        value = self.read_register(register)
        self.write_register(register, value & ~mask)

    # ------------------------------------------------------------------
    # INITIALISATION
    # ------------------------------------------------------------------

    def init_reader(self):
        self.reset()

        self.write_register(self.TMODE_REG, 0x8D)
        self.write_register(self.TPRESCALER_REG, 0x3E)
        self.write_register(self.TRELOAD_REG_L, 30)
        self.write_register(self.TRELOAD_REG_H, 0)

        self.write_register(self.TX_ASK_REG, 0x40)
        self.write_register(self.MODE_REG, 0x3D)

        self.antenna_on()

    def reset(self):
        self.write_register(self.COMMAND_REG, self.SOFT_RESET)
        sleep_ms(50)

    def antenna_on(self):
        if (self.read_register(self.TX_CONTROL_REG) & 0x03) != 0x03:
            self.set_bits(self.TX_CONTROL_REG, 0x03)

    def antenna_off(self):
        self.clear_bits(self.TX_CONTROL_REG, 0x03)

    # ------------------------------------------------------------------
    # LOW-LEVEL CARD COMMUNICATION
    # ------------------------------------------------------------------

    def transceive(self, data):
        """
        Send data to a PICC and receive its response.

        Returns:
            (status, received_data, received_bits)
        """

        irq_enable = 0x77
        wait_irq = 0x30

        # Enable interrupts and clear previous interrupt flags.
        self.write_register(self.COM_IEN_REG, 0x80 | irq_enable)
        self.write_register(self.COM_IRQ_REG, 0x7F)

        # Clear FIFO and stop any previous command.
        self.write_register(self.COMMAND_REG, self.IDLE)
        self.write_register(self.FIFO_LEVEL_REG, 0x80)

        # Write outgoing data to FIFO.
        for value in data:
            self.write_register(self.FIFO_DATA_REG, value)

        # Start transmission.
        self.write_register(self.COMMAND_REG, self.TRANSCEIVE)
        self.set_bits(self.BIT_FRAMING_REG, 0x80)

        # Wait for response or timeout.
        irq = 0

        for _ in range(2000):
            irq = self.read_register(self.COM_IRQ_REG)

            if irq & 0x01 or irq & wait_irq:
                break

        # Stop transmission.
        self.clear_bits(self.BIT_FRAMING_REG, 0x80)

        # Check for timeout.
        if not (irq & wait_irq):
            if irq & 0x01:
                return self.NO_TAG, [], 0

            return self.ERROR, [], 0

        # Check communication errors.
        error = self.read_register(self.ERROR_REG)

        if error & 0x1B:
            return self.ERROR, [], 0

        # Read received data.
        fifo_count = self.read_register(self.FIFO_LEVEL_REG)

        if fifo_count > 64:
            return self.ERROR, [], 0

        last_bits = self.read_register(self.CONTROL_REG) & 0x07

        if fifo_count == 0:
            received_bits = 0
        elif last_bits:
            received_bits = (fifo_count - 1) * 8 + last_bits
        else:
            received_bits = fifo_count * 8

        received_data = [
            self.read_register(self.FIFO_DATA_REG) for _ in range(fifo_count)
        ]

        return self.OK, received_data, received_bits

    # ------------------------------------------------------------------
    # RFID PROTOCOL
    # ------------------------------------------------------------------

    def request(self, mode=REQIDL):
        """
        Request nearby PICCs.

        Returns:
            (status, received_bits)
        """

        # REQA and WUPA are 7-bit commands.
        self.write_register(self.BIT_FRAMING_REG, 0x07)

        status, _, bits = self.transceive([mode])

        if status != self.OK:
            return status, bits

        if bits != 16:
            return self.ERROR, bits

        return self.OK, bits

    def anticoll(self, cascade_level=PICC_ANTICOLL1):
        """
        Perform anti-collision and retrieve a 4-byte UID.

        Returns:
            (status, uid)
        """

        self.write_register(self.BIT_FRAMING_REG, 0x00)

        status, uid, bits = self.transceive(
            [
                cascade_level,
                0x20,
            ]
        )

        if status != self.OK:
            return status, []

        if len(uid) != 5 or bits != 40:
            return self.ERROR, []

        # Validate BCC (Block Check Character).
        checksum = 0

        for value in uid[:4]:
            checksum ^= value

        if checksum != uid[4]:
            return self.ERROR, []

        return self.OK, uid[:4]

    def read_uid(self, mode=REQIDL):
        """
        Detect a tag and retrieve its UID.

        Returns:
            (status, uid)
        """

        status, _ = self.request(mode)

        if status != self.OK:
            return status, None

        status, uid = self.anticoll()

        if status != self.OK:
            return status, None

        return self.OK, bytes(uid)

    # ------------------------------------------------------------------
    # DEBUGGING
    # ------------------------------------------------------------------

    def get_version(self):
        return self.read_register(self.VERSION_REG)
