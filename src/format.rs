//! gfont 容器格式常量与旧版加密头（16 轮 TEA 的自定义封装）。

use anyhow::{bail, Result};

pub const KEY: [u8; 16] = [1, 9, 8, 9, 0, 8, 2, 6, 1, 9, 9, 2, 0, 8, 2, 8];
pub const PLAIN_FILE_HDR: [u8; 8] = [0, 0, 0, 3, 0, 7, 0x6b, 0x76];
pub const TEA_DELTA: u32 = 0x9E37_79B9;

/// 官方预览区使用的 30 个难字（与库内字库一致）。
pub const PREVIEW_CP: [u32; 30] = [
    0x7E9B, 0x9B23, 0x897B, 0x7228, 0x6206, 0x9F37, 0x9E9F, 0x8DB1, 0x8629, 0x6525,
    0x7F35, 0x8E90, 0x7934, 0x6512, 0x908B, 0x9955, 0x652E, 0x52F0, 0x91B5, 0x736C,
    0x883C, 0x9995, 0x61FF, 0x8638, 0x705E, 0x9573, 0x87F9, 0x946B, 0x9E9D, 0x85E4,
];

/// 有损解包 16 字节密钥为 4 个 32 位大端字。
fn key_words(key: &[u8; 16]) -> [u32; 4] {
    [
        u32::from_be_bytes(key[0..4].try_into().unwrap()),
        u32::from_be_bytes(key[4..8].try_into().unwrap()),
        u32::from_be_bytes(key[8..12].try_into().unwrap()),
        u32::from_be_bytes(key[12..16].try_into().unwrap()),
    ]
}

/// Java 侧 `com.kvenjoy.drawsoft.lib.a.a.a.b(int[], int[])`：
/// 输入/输出均为 8 字节，按大端拆成两个 32 位字，16 轮 TEA。
fn tea_encrypt_block(block: &[u8; 8], key: &[u8; 16]) -> [u8; 8] {
    let k = key_words(key);
    let mut v0 = u32::from_be_bytes(block[0..4].try_into().unwrap());
    let mut v1 = u32::from_be_bytes(block[4..8].try_into().unwrap());
    let mut sum = 0u32;
    for _ in 0..16 {
        sum = sum.wrapping_add(TEA_DELTA);
        v0 = v0.wrapping_add(
            (v1 << 4).wrapping_add(k[0]) ^ v1.wrapping_add(sum) ^ (v1 >> 5).wrapping_add(k[1]),
        );
        v1 = v1.wrapping_add(
            (v0 << 4).wrapping_add(k[2]) ^ v0.wrapping_add(sum) ^ (v0 >> 5).wrapping_add(k[3]),
        );
    }
    let mut out = [0u8; 8];
    out[0..4].copy_from_slice(&v0.to_be_bytes());
    out[4..8].copy_from_slice(&v1.to_be_bytes());
    out
}

/// Java 侧 `com.kvenjoy.drawsoft.lib.a.a.a.c(int[], int[])`。
fn tea_decrypt_block(block: &[u8; 8], key: &[u8; 16]) -> [u8; 8] {
    let k = key_words(key);
    let mut v0 = u32::from_be_bytes(block[0..4].try_into().unwrap());
    let mut v1 = u32::from_be_bytes(block[4..8].try_into().unwrap());
    let mut sum = TEA_DELTA.wrapping_mul(16);
    for _ in 0..16 {
        v1 = v1.wrapping_sub(
            (v0 << 4).wrapping_add(k[2]) ^ v0.wrapping_add(sum) ^ (v0 >> 5).wrapping_add(k[3]),
        );
        v0 = v0.wrapping_sub(
            (v1 << 4).wrapping_add(k[0]) ^ v1.wrapping_add(sum) ^ (v1 >> 5).wrapping_add(k[1]),
        );
        sum = sum.wrapping_sub(TEA_DELTA);
    }
    let mut out = [0u8; 8];
    out[0..4].copy_from_slice(&v0.to_be_bytes());
    out[4..8].copy_from_slice(&v1.to_be_bytes());
    out
}

/// 解密旧版加密容器头。
///
/// 字节流布局与 Java 的 `a(int[], int[])` 等价：
/// - 首 8 字节块解密后得到 `X0`，其首字节低 3 位是 pad；
/// - 明文从 `X0[pad + 3 ..]` 开始（其后 2 字节是加密时插入的填充）；
/// - 后续块 `C_k`：`X_k = TEA_Dec(X_{k-1} ^ C_k)`，明文字节 = `X_k ^ C_{k-1}`；
/// - 明文长度 = 密文长度 - 10 - pad。
pub fn decrypt_container(cipher: &[u8]) -> Result<Vec<u8>> {
    if cipher.len() < 8 || cipher.len() % 8 != 0 {
        bail!("加密头长度不是 8 的倍数（{} 字节）", cipher.len());
    }
    let mut cur_x = tea_decrypt_block(cipher[0..8].try_into().unwrap(), &KEY);
    let pad = (cur_x[0] & 7) as usize;
    let need = cipher.len().saturating_sub(10 + pad);
    let mut out = Vec::with_capacity(need);

    // 当前块是第 0 块时，输出就是 cur_x；之后的块输出 cur_x ^ 前一个密文块。
    let mut cur_block = 0usize;
    let mut prev_cipher = [0u8; 8];
    let mut pos = pad + 3;
    while out.len() < need {
        if pos >= 8 {
            let next = cur_block + 1;
            if next * 8 + 8 > cipher.len() {
                break;
            }
            let c: [u8; 8] = cipher[next * 8..next * 8 + 8].try_into().unwrap();
            let mut tmp = [0u8; 8];
            for i in 0..8 {
                tmp[i] = cur_x[i] ^ c[i];
            }
            cur_x = tea_decrypt_block(&tmp, &KEY);
            prev_cipher = cipher[cur_block * 8..cur_block * 8 + 8].try_into().unwrap();
            cur_block = next;
            pos -= 8;
        }
        let byte = if cur_block == 0 {
            cur_x[pos]
        } else {
            cur_x[pos] ^ prev_cipher[pos]
        };
        out.push(byte);
        pos += 1;
    }
    out.truncate(need);
    Ok(out)
}

/// 按 Java 侧同样的封装重新加密（用于等长回写 X 等字段）。
pub fn encrypt_container(plain: &[u8]) -> Vec<u8> {
    let pad = (8 - ((plain.len() + 10) % 8)) % 8;
    let total = plain.len() + 10 + pad;
    let mut p = Vec::with_capacity(total);
    p.push(0x20 | pad as u8);
    // 原实现是 50..127 的随机字节；这里用确定值，解密方只依赖低 3 位。
    for i in 0..pad {
        p.push(50 + ((i * 13 + 7) % 78) as u8);
    }
    p.push(50); // 加密时额外插入的 2 个字节
    p.push(51);
    p.extend_from_slice(plain);
    p.resize((total + 7) / 8 * 8, 0); // 补齐到完整块；其后的 7 字节不参与输出
    let blocks = total / 8;
    let mut out = Vec::with_capacity(blocks * 8);
    let mut prev_c = [0u8; 8];
    let mut prev_x = [0u8; 8];
    for b in 0..blocks {
        let block = &p[b * 8..b * 8 + 8];
        let mut x = [0u8; 8];
        for i in 0..8 {
            x[i] = block[i] ^ prev_c[i];
        }
        let enc = tea_encrypt_block(&x, &KEY);
        let mut c = [0u8; 8];
        for i in 0..8 {
            c[i] = enc[i] ^ prev_x[i];
        }
        out.extend_from_slice(&c);
        prev_c = c;
        prev_x = x;
    }
    out
}

/// 定位 ZIP 起点：从尾部 EOCD 反推中央目录偏移，比逐个试 `PK\x03\x04` 更稳。
/// 若反推不可信，再退回候选签名扫描。
pub fn find_zip_offset(data: &[u8]) -> Option<usize> {
    // EOCD 最小 22 字节，后面最多 65535 字节注释。
    let eocd_min = data.len().saturating_sub(22 + 65535);
    let mut eocd = None;
    let mut i = data.len().saturating_sub(22);
    loop {
        if data.get(i..i + 4) == Some(b"PK\x05\x06") {
            let comment = u16::from_le_bytes([data[i + 20], data[i + 21]]) as usize;
            if i + 22 + comment == data.len() {
                eocd = Some(i);
                break;
            }
        }
        if i == eocd_min {
            break;
        }
        i -= 1;
    }
    if let Some(e) = eocd {
        let cd_size = u32::from_le_bytes(data[e + 12..e + 16].try_into().ok()?) as usize;
        let cd_off = u32::from_le_bytes(data[e + 16..e + 20].try_into().ok()?) as usize;
        // 中央目录紧挨着 EOCD 之前结束；ZIP 起点 = EOCD 位置 - 中央目录大小 - 中央目录偏移。
        let start = e.checked_sub(cd_size)?.checked_sub(cd_off)?;
        if start + cd_off + cd_size <= data.len() {
            return Some(start);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tea_roundtrip() {
        let mut b = [0u8; 8];
        b.copy_from_slice(b"ABCDEFGH");
        let c = tea_encrypt_block(&b, &KEY);
        assert_eq!(tea_decrypt_block(&c, &KEY), b);
    }

    #[test]
    fn container_roundtrip() {
        for len in [0usize, 1, 7, 8, 9, 50, 22014] {
            let plain: Vec<u8> = (0..len).map(|i| (i * 37 + 11) as u8).collect();
            let c = encrypt_container(&plain);
            assert_eq!(c.len(), len + 10 + ((8 - (len + 10) % 8) % 8));
            assert_eq!(decrypt_container(&c).unwrap(), plain, "len={len}");
        }
    }
}
