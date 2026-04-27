import serial
import time
import re
import winreg
import sys
import configparser


# initiliazed
config = configparser.ConfigParser()
config.read('settings.ini')
if 'limit' not in config or 'version_expected' not in config['limit']:
    raise Exception("Missing 'version_expected' in the 'limit' section of limit.ini")
elif 'COMPORT' not in config or 'port' not in config['COMPORT']:
    raise Exception("Missing 'port' in the 'COMPORT' section of settings.ini")
else:
    version_expected = config['limit']['version_expected']
    com_port = config['COMPORT']['port']

# read COM PORT from regedit
# def get_com_port(value_name: str = None) -> str:
#     with  winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
#         value, value_type = winreg.QueryValueEx(key, value_name)
       
#     return value if value else None # Bugs might be here


#COM Port need to be update instead?
def open_serial_port(com_port: str) -> serial.Serial:
    ser = serial.Serial(
        com_port,   
        baudrate=115200,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE, 
        timeout=0.1,
        xonxoff=False,
        rtscts=False,
        dsrdtr=False)

    print ("Serial port opened: " + ser.name)
    return ser

def save_file(filename: str, content: str):
    with open(filename, 'a+') as file:
        file.write(content)


def code_framework(func):
    def wrapper(*args, **kwargs):
        start_time = time.time()
        print ("Plug in the SD card and turn on the device andpress enter to continue (once the switch flip to on)...")
        input()
        # detect COM port and open serial port
        #com_port = get_com_port(value_name=r"\Device\USBSER000")
        ser = open_serial_port(com_port)
        start_time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(start_time))

        print("Initializing the fixture...")
        print(f"Serial port: {ser.name}")
        # some delay for linux to boot up and get ready to receive commands, can be adjust if needed
        time.sleep(8)
        #progress_bar()
        
        response = read_boot_response(ser=ser)
        print ("Boot response: " + response)
        u_boot_version = read_pattern(regex = "U-Boot\s(\d{4}.\d{2}(-\w+)?)", statement = response)
        if u_boot_version is None:
            print("U-Boot version not found in the boot response.")
            input()
            print("U-Boot version not found in the boot response.Please restart and don't wait too long to boot up the device.")
        if len(u_boot_version) == 2:
            if u_boot_version[1] is None:
            # no suffix version
                print ("U-Boot version: " + ''.join(u_boot_version) if u_boot_version else "U-Boot version not found.")
                print("U-Boot version not found in the boot response.Please restart and don't wait too long to boot up the device.")
               
            elif u_boot_version[1] is not None:
            # with suffix version
                print ("U-Boot version: " + ''.join(u_boot_version[0]) if u_boot_version else "U-Boot version found not found.")
                u_boot_version =''.join(u_boot_version[0])
               
        elif len(u_boot_version) == 1:
            print ("U-Boot version: " + ''.join(u_boot_version) if u_boot_version else "U-Boot version not found.")
            u_boot_version =''.join(u_boot_version)
             # flatten the tuple to string
        else:
            print("Unexpected U-Boot version format.")
            
        response = ""
        time.sleep(10)
        print ("Wait complete")
        response = read_boot_response(ser=ser) 
        print ("Boot response: " + response)
        print ("Scan the serial number and press enter to continue (after OLED Display On)...")
        serial_number = input("> ")
        args = (ser,''.join(u_boot_version) if u_boot_version else None)
        result = func(*args, **kwargs)
        print (result)
        end_time = time.time()
        elapsed_time = end_time - start_time
        print(f"Time taken to execute {func.__name__}: {elapsed_time:.2f} seconds")
        print("Press Enter to Exit the program...")
        input()
        # save file at here
        save_file("scan_results.txt", f"Serial Number: {serial_number} \n, log_time : {start_time_str}, \n, response: {result[1]}, \n, u-boot Version: {result[2]}, \n, Status: {'Passed' if result[0] == True else 'Failed'}, \n, Time taken: {elapsed_time:.2f} seconds\n, -----------------------------\n")
        return result
    return wrapper


def send_cmd(cmd, ser: serial.Serial = None):
    ser.write((cmd+ "\r\n").encode())


def read_boot_response(ser: serial.Serial = None) -> str:
    retry_loop = 0
    response = ""
    while True:
        if ser.in_waiting:
            data = ser.read(ser.in_waiting).decode(errors="ignore")
            response += data
        else:
            break
    return response if response else None


def read_response(retry:int = 5, ser: serial.Serial = None,cmd_use_in: str = None) -> str:
    retry_loop = 0
    response = ""
    while True and retry_loop < retry:
        if ser.in_waiting:
            time.sleep(2)
            data = ser.read(ser.in_waiting).decode(errors="ignore")
            response += data
            print("Received data: " + data)
            cmd_tuple =read_pattern(regex = "(\w+)\\r\\n([\s\S]*?)\\r\\n\\x1b", statement = response)
            print (cmd_tuple)
            found, expected_cmd_out = extract_tuple_from_pattern(cmd_tuple,cmd_use_in)
            #cmd_output  =read_pattern(regex = "\[0;31m(\w+)>\\x1b\[m \\r\\n\\x1b\[0;31m(\w+)>\\x1b\[m", statement = response)
            #successfully_out1, successfully_out2 = extract_tuple_from_pattern(cmd_output)    
            if found:
                print("Command executed successfully!")
                return expected_cmd_out
            else:
                # read from response
                retry_loop += 1
                if retry_loop >= retry:
                    print("Failed to connect after retrying " + str(retry) + " times.")
                    raise Exception("Failed to connect after retrying " + str(retry) + " times.")
        else:
            retry_loop += 1
            time.sleep(2)
            # most probably device booted up complete so we can send command directly to run
            print ("No response received, retrying... (" + str(retry_loop) + "/" + str(retry) + ")")
            if retry_loop >= retry:
                raise Exception("Failed to connect after retrying " + str(retry) + " times. Please check the SD card is inserted properly and the device is powered on.")
                break        
    if  retry_loop >= retry:
        raise Exception("Failed to connect after retrying " + str(retry) + " times.")
    #return response.strip()

# single responsibility
def read_pattern(regex:str, statement: str) -> tuple:
    regex = re.compile(regex, flags= re.MULTILINE | re.UNICODE)
    matches = regex.findall(statement)
    #return tuple(matches[0]) if matches else (None, None)
    
    if len(matches) == 0:
        return None, None
    elif len(matches) == 1:  
        return tuple(matches[0])
    
    else:
        for match_num, match in enumerate(matches, start=1):
            print(f"Match {match_num} was found at  {match}")
        return tuple(matches)  # return the first match as default, can be adjust if needed

    # for group_num, group in enumerate(match.groups(), start=1):
    #     print(f"Group {group_num} found at {match.start(group_num)}-{match.end(group_num)}: {group}")

# single responsibility
def extract_tuple_from_pattern(tuple_value: tuple, expected_value_cmd_in: str = None) -> tuple:
    found = False
    if type(tuple_value[0]) == str: # one input with one output only (one set)
        for items in tuple_value:
            if items == expected_value_cmd_in and items[1] != "": 
                print(f"Extracted value: {items[0]} , {items[1]}")
                found = True
                break
            else:
                print("No value extracted.")
                found = False
    elif type(tuple_value[0]) == tuple:
        for items in tuple_value:
            if items[0] == expected_value_cmd_in and items[1] != "": 
                print(f"Extracted value: {items[0]} , {items[1]}")
                found = True
                break
            else:
                print("No value extracted.")
                found = False
    else:
        print("Unexpected format.")
        found = False
        

    if found:
        if type(tuple_value[0]) == tuple: # one input with one output only (one set
            return True , tuple_value[1][1] if tuple_value[1][1] != "" else None
        else: # string flatten
            return True , tuple_value[1] if tuple_value[1] != "" else None
    return False , None

#regex = (\w+)\\r\\n(\w+)\\r\\n\\x1b
def progress_bar():
    
    duration = 10      # total time in seconds
    steps = 50         # size of the bar

    for i in range(steps + 1):
        percent = i / steps
        bar = "#" * i + "-" * (steps - i)
        sys.stdout.write(f"\r[{bar}] {int(percent * 100)}%")
        sys.stdout.flush()
        time.sleep(0.25)

    print("\nDone")

# while True:
#     if ser.in_waiting:
#         data = ser.read(ser.in_waiting).decode(errors="ignore")
#         print(data, end="")

#     cmd = input("> ")
#     send_cmd(cmd)

#1. Need to read zynq words at there if yes, connected successfully else will keep sending commands and reading responses until we get the expected response. We can use regex to match the expected response.
@code_framework
def main(ser_obj: serial.Serial,uboot_version: str = None) -> tuple:

    print("sdcard-image check test!")
    print(f"Serial port: {ser_obj.name}")
    # some delay for linux to boot up and get ready to receive commands, can be adjust if needed
    # progress_bar()
    # response = read_boot_response(ser=ser_obj)
    # print ("Boot response: " + response)
    # u_boot_version = read_pattern(regex = "U-Boot\s(\d{4}.\d{2})", statement = response)
    # if u_boot_version is None:
    #     print("U-Boot version not found in the boot response.")
    #     raise Exception("U-Boot version not found in the boot response.Please restart and don't wait too long to boot up the device.")
    # print ("U-Boot version: " + ''.join(u_boot_version) if u_boot_version else "U-Boot version not found.")
    # response = ""
    # time.sleep(15)
    # response = read_boot_response(ser=ser_obj) 
    # print ("Boot response: " + response)
    #complete = read_pattern(regex = r"rcS\sComplete", statement = response)
    #print ("load complete: " + True if "".join(complete) =='rcS Complete' else False )
    progress_bar()
    send_cmd("whoami", ser_obj)
    response = read_response(retry= 10, ser=ser_obj,cmd_use_in="whoami")
    print(response)
    if response == "root":
        print("Successfully connected to the device!")
    else:
        print("Failed to connect to the device.")
        print("Exiting...")
        return False, "Failed to connect to the device."
    # send free comand to check the memory status
    send_cmd("free", ser_obj)
    time.sleep(0.5)
    response = read_response(retry= 5, ser=ser_obj,cmd_use_in="free")
    print("Response: " + response)
    # do some extra processing if needed
    if response == None:
        value = "Failed to get memory status."
        print(value)
        return False, value
    memory_space_tuple = read_pattern(regex = "Mem:\s+(\w+)", statement = response.strip())
    total_memory = memory_space_tuple if memory_space_tuple else None
    
    total_memory_int = int("".join(map(str, total_memory))) if total_memory else None
    # below is tuple: 
    if (total_memory_int< 750000 and total_memory_int > 384000) and uboot_version== version_expected:
        print("Memory status is good and version is correct.")    
        print("\033[92m")
        print("""
        ██████╗  █████╗ ███████╗███████╗
        ██╔══██╗██╔══██╗██╔════╝██╔════╝
        ██████╔╝███████║███████╗███████╗
        ██╔═══╝ ██╔══██║╚════██║╚════██║
        ██║     ██║  ██║███████║███████║
        ╚═╝     ╚═╝  ╚═╝╚══════╝╚══════╝
        """)
        print("\033[0m")
        return True, response.strip(), uboot_version
    else:
        print("Memory status is not good or version is incorrect.")
        
        print("\033[91m")
        print("""
    ███████╗ █████╗ ██╗██╗
    ██╔════╝██╔══██╗██║██║
    █████╗  ███████║██║██║
    ██╔══╝  ██╔══██║██║██║
    ██║     ██║  ██║██║███████╗
    ╚═╝     ╚═╝  ╚═╝╚═╝╚══════╝
    """)
        print("\033[0m")
        print("Exiting...")
        return False, response.strip(),uboot_version if uboot_version else None
      


if __name__ == "__main__":
    main()
