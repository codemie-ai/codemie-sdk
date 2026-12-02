import { z } from "zod";

/** Idempotency-Key of a hosted write: 16 to 128 characters of letters, digits and `._:-`. */
export const idempotencyKeySchema = z.string().regex(/^[A-Za-z0-9._:-]{16,128}$/);

/** Client marker header value: non-empty and free of line breaks. */
export const clientMarkerSchema = z
  .string()
  .min(1)
  .refine((value) => !/[\r\n]/.test(value), { message: "must not contain CR or LF" });
