import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * クラス名をまとめる。shadcn/ui の部品が使う定番のヘルパー。
 *
 * 条件付きのクラスを書けるうえ (clsx)、
 * 後から渡したクラスが前のものを上書きしてくれる (tailwind-merge)。
 * 例: cn("px-2", "px-4") → "px-4"
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
