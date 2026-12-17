use std::net::SocketAddr;
/// PID and creation time on the same process handle. PID alone can be recycled.
pub type Identity = (u32, u64);
#[cfg(not(windows))]
pub fn check(_: SocketAddr, _: SocketAddr, _: bool, path: &str) -> Option<Identity> {
    (path == "local-test-only").then_some((0, 0))
}
#[cfg(windows)]
mod win {
    use super::*;
    use windows_sys::Win32::{
        Foundation::*,
        NetworkManagement::IpHelper::*,
        System::{Diagnostics::ToolHelp::*, Threading::*},
    };
    fn image(pid: u32) -> Option<(String, u64)> {
        unsafe {
            let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if h.is_null() {
                return None;
            }
            let mut buf = [0u16; 32768];
            let mut n = buf.len() as u32;
            let ok = QueryFullProcessImageNameW(h, 0, buf.as_mut_ptr(), &mut n);
            let mut times = [std::mem::zeroed::<FILETIME>(); 4];
            let [created, exit, kernel, user] = &mut times;
            let valid = GetProcessTimes(h, created, exit, kernel, user);
            CloseHandle(h);
            (ok != 0 && valid != 0).then(|| {
                (
                    String::from_utf16_lossy(&buf[..n as usize]),
                    ((created.dwHighDateTime as u64) << 32) | created.dwLowDateTime as u64,
                )
            })
        }
    }
    pub fn children(parent: &str) -> Vec<String> {
        let mut paths = Vec::new();
        unsafe {
            let h = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if h == INVALID_HANDLE_VALUE {
                return paths;
            }
            let mut entry: PROCESSENTRY32W = std::mem::zeroed();
            entry.dwSize = std::mem::size_of_val(&entry) as u32;
            let mut ok = Process32FirstW(h, &mut entry);
            while ok != 0 {
                if let Some((name, born)) = image(entry.th32ParentProcessID) {
                    if name.eq_ignore_ascii_case(parent) {
                        if let Some((child, created)) = image(entry.th32ProcessID) {
                            if born <= created {
                                paths.push(child)
                            }
                        }
                    }
                }
                ok = Process32NextW(h, &mut entry);
            }
            CloseHandle(h);
        }
        paths.sort();
        paths.dedup();
        paths
    }
    pub fn apps() -> Vec<String> {
        let mut paths = vec![];
        unsafe {
            let h = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if h == INVALID_HANDLE_VALUE {
                return paths;
            }
            let mut entry: PROCESSENTRY32W = std::mem::zeroed();
            entry.dwSize = std::mem::size_of_val(&entry) as u32;
            let mut ok = Process32FirstW(h, &mut entry);
            while ok != 0 {
                if let Some((p, _)) = image(entry.th32ProcessID) {
                    paths.push(p)
                }
                ok = Process32NextW(h, &mut entry)
            }
            CloseHandle(h);
        }
        paths.sort();
        paths.dedup();
        paths
    }
    pub fn check(addr: SocketAddr, bind: SocketAddr, tcp: bool, path: &str) -> Option<Identity> {
        // IP Helper IPv4 OWNER_PID tables contain a DWORD count followed by DWORD fields.
        let (get, class, width, offset) = if tcp {
            (
                GetExtendedTcpTable
                    as unsafe extern "system" fn(
                        *mut std::ffi::c_void,
                        *mut u32,
                        i32,
                        u32,
                        i32,
                        u32,
                    ) -> u32,
                TCP_TABLE_OWNER_PID_CONNECTIONS,
                6,
                1,
            )
        } else {
            (GetExtendedUdpTable as _, UDP_TABLE_OWNER_PID, 3, 0)
        };
        let mut v = vec![0u32; 4096];
        let mut size = 16384;
        for _ in 0..2 {
            let rc = unsafe { get(v.as_mut_ptr().cast(), &mut size, 0, 2, class, 0) };
            if rc == ERROR_INSUFFICIENT_BUFFER && size <= 4_194_304 {
                v.resize(size.div_ceil(4) as usize, 0);
                continue;
            }
            if rc != 0 {
                return None;
            }
            let lo = u32::from_ne_bytes([127, 0, 0, 1]);
            let mut ids = v[1..]
                .chunks_exact(width)
                .take(v[0] as usize)
                .filter(|r| {
                    (r[offset] == lo || (!tcp && r[offset] == 0))
                        && u16::from_be(r[offset + 1] as u16) == addr.port()
                        && (!tcp || (r[3] == lo && u16::from_be(r[4] as u16) == bind.port()))
                })
                .map(|r| r[width - 1]);
            let pid = ids.next()?;
            let (name, created) = image(pid)?;
            return (ids.next().is_none() && name.eq_ignore_ascii_case(path))
                .then_some((pid, created));
        }
        None
    }
}
#[cfg(windows)]
pub use win::*;
