import io
import ipaddress
import os
from typing import BinaryIO, Callable, Optional
XdbStructure20 = 2
XdbStructure30 = 3
XdbIPv4Id = 4
XdbIPv6Id = 6
HeaderInfoLength = 256
VectorIndexRows = 256
VectorIndexCols = 256
VectorIndexSize = 8
VectorIndexLength = 524288

class Header(object):

    def __init__(self, buff: bytes) -> None:
        self.version = le_get_uint16(buff, 0)
        self.indexPolicy = le_get_uint16(buff, 2)
        self.createdAt = le_get_uint32(buff, 4)
        self.startIndexPtr = le_get_uint32(buff, 8)
        self.endIndexPtr = le_get_uint32(buff, 12)
        self.ipVersion = le_get_uint16(buff, 16)
        self.runtimePtrBytes = le_get_uint16(buff, 18)
        self.buff = buff

    def __str__(self) -> str:
        return '{{\n    "version": {},\n    "indexPolicy": {},\n    "createdAt": {},\n    "startIndexPtr": {},\n    "endIndexPtr": {},\n    "ipVersion": {},\n    "runtimePtrBytes": {}\n}}'.format(self.version, self.indexPolicy, self.createdAt, self.startIndexPtr, self.endIndexPtr, self.ipVersion, self.runtimePtrBytes)

def parse_ip(ip_string: str) -> bytes:
    try:
        return ipaddress.ip_address(ip_string).packed
    except ValueError:
        raise ValueError('invalid ip address `{}`'.format(ip_string))

def ip_to_string(ip_bytes: bytes) -> str:
    if isinstance(ip_bytes, bytes):
        return str(ipaddress.ip_address(ip_bytes))
    else:
        raise ValueError('invalid bytes ip `{}`'.format(ip_bytes))

def ip_compare(ip1: bytes, ip2: bytes) -> int:
    if ip1 > ip2:
        return 1
    elif ip1 < ip2:
        return -1
    else:
        return 0

def ip_sub_compare(ip1: bytes, buff: bytes, offset: int) -> int:
    ip2 = buff[offset:offset + len(ip1)]
    if ip1 > ip2:
        return 1
    elif ip1 < ip2:
        return -1
    else:
        return 0

class Version(object):

    def __init__(self, id: int, name: str, byte_num: int, index_size: int, ip_compare: Callable[[bytes, bytes, int], int]) -> None:
        self.id = id
        self.name = name
        self.byte_num = byte_num
        self.index_size = index_size
        self._ip_compare = ip_compare

    def ip_compare(self, ip1: bytes, ip2: bytes) -> int:
        return self._ip_compare(ip1, ip2, 0)

    def ip_sub_compare(self, ip1: bytes, buff: bytes, offset: int) -> int:
        return self._ip_compare(ip1, buff, offset)

    def __str__(self) -> str:
        return '{{"id": {}, "name": "{}", "bytes": {}, "index_size": {}}}'.format(self.id, self.name, self.byte_num, self.index_size)

def _v4_sub_compare(ip1: bytes, buff: bytes, offset: int) -> int:
    j = offset + len(ip1) - 1
    for i in range(len(ip1)):
        i1 = ip1[i]
        i2 = buff[j]
        if i1 < i2:
            return -1
        if i1 > i2:
            return 1
        j = j - 1
    return 0
IPv4 = Version(XdbIPv4Id, 'IPv4', 4, 14, _v4_sub_compare)
IPv6 = Version(XdbIPv6Id, 'IPv6', 16, 38, ip_sub_compare)

def version_from_name(name: str) -> Optional[Version]:
    u_name = name.upper()
    if u_name == 'IPV4' or u_name == 'V4':
        return IPv4
    elif u_name == 'IPV6' or u_name == 'V6':
        return IPv6
    else:
        return None

def version_from_header(header: Header) -> Optional[Version]:
    if header.version < XdbStructure30:
        return IPv4
    ip_version = header.ipVersion
    if ip_version == XdbIPv4Id:
        return IPv4
    elif ip_version == XdbIPv6Id:
        return IPv6
    else:
        return None

def le_get_uint32(buff: bytes, offset: int) -> int:
    """
    decode an unsigned 4-bytes int from a buffer started from offset
    with little byte endian
    """
    return buff[offset] & 255 | buff[offset + 1] << 8 & 65280 | buff[offset + 2] << 16 & 16711680 | buff[offset + 3] << 24 & 4278190080

def le_get_uint16(buff: bytes, offset: int) -> int:
    """
    decode an unsigned 2-bytes short from a buffer started from offset
    with little byte endian
    """
    return buff[offset] & 255 | buff[offset + 1] << 8 & 65280

def load_header(handle: BinaryIO) -> Header:
    """
    load xdb header from a specified file handle
    """
    handle.seek(0)
    return Header(handle.read(HeaderInfoLength))

def load_header_from_file(db_file: str) -> Header:
    handle = io.open(db_file, 'rb')
    header = load_header(handle)
    handle.close()
    return header

def load_vector_index(handle: BinaryIO) -> bytes:
    """
    load xdb vector index from a specified file handle
    """
    handle.seek(HeaderInfoLength)
    return handle.read(VectorIndexLength)

def load_vector_index_from_file(db_file: str) -> bytes:
    handle = io.open(db_file, 'rb')
    v_index = load_vector_index(handle)
    handle.close()
    return v_index

def load_content(handle: BinaryIO) -> bytes:
    """
    load the whole xdb content from a specified file handle
    """
    handle.seek(0)
    return handle.read()

def load_content_from_file(db_file: str) -> bytes:
    handle = io.open(db_file, 'rb')
    c_buff = load_content(handle)
    handle.close()
    return c_buff

def verify(handle: BinaryIO) -> None:
    header = load_header(handle)
    runtime_ptr_bytes = 0
    if header.version == XdbStructure20:
        runtime_ptr_bytes = 4
    elif header.version == XdbStructure30:
        runtime_ptr_bytes = header.runtimePtrBytes
    else:
        raise ValueError('invalid structure version {}'.format(header.version))
    max_file_ptr = (1 << runtime_ptr_bytes * 8) - 1
    __file_bytes = os.stat(handle.fileno()).st_size
    if __file_bytes > max_file_ptr:
        raise Exception('xdb file exceeds the maximum supported bytes: {}'.format(max_file_ptr))

def verify_from_file(db_file: str) -> None:
    handle = io.open(db_file, 'rb')
    verify(handle)
    handle.close()
