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
