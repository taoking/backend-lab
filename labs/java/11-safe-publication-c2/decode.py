"""Decode HotSpot's raw AArch64 nmethod bytes without hsdis."""
import re
import subprocess
from pathlib import Path


HEADER = re.compile(r"^Compiled method \(c2\)\s+\d+\s+(\d+)\s+([\w.$]+::\w+)", re.M)
MACHINE_CODE = re.compile(r"\[MachCode\]\n(.*?)\[/MachCode\]", re.S)
BYTES = re.compile(r"^\s*(0x[0-9a-f]+):\s+([0-9a-f]{4}(?:[0-9a-f |]*))\s*$", re.M)


def decode(text, method, directory):
    headers = [match for match in HEADER.finditer(text) if match[2] == method]
    if len(headers) != 1:
        raise ValueError(f"{method}: expected one ordinary C2 version, found {len(headers)}")
    header = headers[0]
    block = MACHINE_CODE.search(text, header.end())
    start, end = (int(value, 16) for value in re.search(
        r"main code\s+\[(0x[0-9a-f]+),(0x[0-9a-f]+)\]", text[header.end():block.start()]
    ).groups())
    words = []
    for line in BYTES.finditer(block[1]):
        address = int(line[1], 16)
        if not start <= address < end:
            continue
        raw = bytes.fromhex(line[2].replace("|", " "))
        if address != start + 4 * len(words) or len(raw) % 4 or address + len(raw) > end:
            raise ValueError(f"Noncontiguous bytes at {address:#x}")
        words.extend(int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4))
    if 4 * len(words) != end - start:
        raise ValueError(f"Incomplete main code for {method}")
    assembly = directory / "code.s"
    obj = directory / "code.o"
    assembly.write_text(".text\n" + "".join(f".inst 0x{word:08x}\n" for word in words))
    subprocess.run(["xcrun", "clang", "-arch", "arm64", "-c", assembly, "-o", obj], check=True)
    disassembly = subprocess.check_output(["xcrun", "llvm-objdump", "-d", "--disassemble-zeroes", obj], text=True)
    rows = re.findall(r"^[ \t]*([0-9a-f]+):[ \t]+([0-9a-f]{8})[ \t]+(.+)$", disassembly, re.M)
    if [(int(offset, 16), int(word, 16)) for offset, word, _ in rows] != [
        (4 * i, word) for i, word in enumerate(words)
    ]:
        raise ValueError(f"objdump offset/word mismatch for {method}")
    evidence = text[header.start():block.end()]
    decoded = ["runtime PC        object offset  word      instruction (targets are object offsets)"]
    for offset, word, instruction in rows:
        relative = int(offset, 16)
        decoded.append(f"{start + relative:016x}  +0x{relative:03x}         {word}  {instruction}")
    return header[1], start, evidence + "\n" + "\n".join(decoded)
