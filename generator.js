const CHARS = {
  lower:   'abcdefghijklmnopqrstuvwxyz',
  upper:   'ABCDEFGHIJKLMNOPQRSTUVWXYZ',
  numbers: '0123456789',
  symbols: '!@#$%^&*()-_=+[]{}|;:,.<>?'
};

export function generatePassword({ length = 16, upper = true, numbers = true, symbols = true } = {}) {
  let pool = CHARS.lower;
  if (upper)   pool += CHARS.upper;
  if (numbers) pool += CHARS.numbers;
  if (symbols) pool += CHARS.symbols;

  const arr = crypto.getRandomValues(new Uint32Array(length));
  return Array.from(arr, n => pool[n % pool.length]).join('');
}

export function checkStrength(password) {
  if (!password) return { level: 'none', score: 0 };

  let score = 0;
  if (password.length >= 8)  score++;
  if (password.length >= 12) score++;
  if (password.length >= 16) score++;
  if (/[A-Z]/.test(password))        score++;
  if (/[0-9]/.test(password))        score++;
  if (/[^A-Za-z0-9]/.test(password)) score++;

  if (score <= 2) return { level: 'weak',   score };
  if (score <= 4) return { level: 'fair',   score };
  return           { level: 'strong', score };
}
