// The caller borrows a NUL-terminated buffer until the next solve on this thread.
// No allocation, deallocation or deserialisation by foreign callers.
use std::{
    cell::RefCell,
    ffi::{CString, c_char},
    ptr,
};

thread_local! {
    static SNAPSHOT: RefCell<Option<CString>> = const { RefCell::new(None) };
}

#[unsafe(no_mangle)]
pub extern "C" fn lilipli_skirt_json(cm: u32, body: u32, firm: u32) -> *const c_char {
    lilipli_draft_json(cm, body, firm, 82)
}

#[unsafe(no_mangle)]
pub extern "C" fn lilipli_draft_json(cm: u32, body: u32, firm: u32, flare: u32) -> *const c_char {
    SNAPSHOT.with(|slot| {
        let mut slot = slot.borrow_mut();
        *slot = None;
        let fabric = match firm {
            0 => "soft",
            1 => "firm",
            _ => return ptr::null(),
        };
        *slot = crate::draft(cm, body, fabric, flare)
            .ok()
            .and_then(|s| CString::new(s).ok());
        slot.as_ref().map_or(ptr::null(), |s| s.as_ptr())
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn lilipli_json_len() -> usize {
    SNAPSHOT.with(|slot| slot.borrow().as_ref().map_or(0, |s| s.as_bytes().len()))
}

// Only expose storage owned by Rust. No untrusted address is dereferenced.
// On success the same buffer holds 8 little-endian doubles per vertex.
thread_local! {
    static FRAME:RefCell<(Vec<u8>,bool)>=const{RefCell::new((Vec::new(),false))};
}
#[unsafe(no_mangle)]
pub extern "C" fn lilipli_frame_buffer(len: usize) -> *mut u8 {
    FRAME.with(|cell| {
        let mut state = cell.borrow_mut();
        let (data, ready) = &mut *state;
        *ready = false;
        data.clear();
        if !(32..=crate::frame::MAX_BYTES).contains(&len) || len % 8 != 0 {
            return ptr::null_mut();
        }
        *ready = true;
        data.resize(len, 0);
        data.as_mut_ptr()
    })
}
#[unsafe(no_mangle)]
pub extern "C" fn lilipli_frame_solve() -> usize {
    FRAME.with(|cell| {
        let mut state = cell.borrow_mut();
        let (data, ready) = &mut *state;
        if !std::mem::take(ready) {
            return 0;
        }
        let size = match crate::frame::solve(data) {
            Ok(bytes) => {
                data[..bytes.len()].copy_from_slice(&bytes);
                bytes.len()
            }
            Err(_) => 0,
        };
        // Do not accept a second call on stale input. Keep bytes initialised
        // and allocated for the caller until frame_buffer is used again.
        if size > 0 {
            data.truncate(size);
        } else {
            data.clear();
        }
        size
    })
}
