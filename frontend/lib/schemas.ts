import { z } from "zod";

export const GenderEnum = z.enum(["MALE", "FEMALE"]);
export const InterestedInEnum = z.enum(["MALE", "FEMALE", "BOTH"]);
export const IntentEnum = z.enum(["DATING", "FRIENDSHIP", "BOTH"]);

export function bucketHeightCm(val: number | null | undefined): number | null {
  if (val === null || val === undefined || Number.isNaN(val)) return null;
  return Math.max(100, Math.min(250, Math.round(val / 5) * 5));
}

export const SignupSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(10, "Password must be at least 10 characters").max(128),
  date_of_birth: z.string().refine((val) => {
    const dob = new Date(val);
    if (Number.isNaN(dob.getTime())) return false;
    const today = new Date();
    let age = today.getFullYear() - dob.getFullYear();
    const m = today.getMonth() - dob.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < dob.getDate())) {
      age--;
    }
    return age >= 18 && age <= 110;
  }, "You must be at least 18 years old to use MatchLab"),
  display_name: z.string().min(2).max(80),
  gender: GenderEnum,
  interested_in: InterestedInEnum.optional(),
  intent: IntentEnum.default("BOTH"),
  city: z.string().min(2).max(120),
  coarse_lat: z.number().min(-90).max(90),
  coarse_lon: z.number().min(-180).max(180),
});

export const ProfileUpdateSchema = z.object({
  display_name: z.string().min(2).max(80),
  gender: GenderEnum,
  interested_in: InterestedInEnum,
  intent: IntentEnum,
  city: z.string().min(2).max(120),
  coarse_lat: z.number().min(-90).max(90),
  coarse_lon: z.number().min(-180).max(180),
  bio: z.string().max(500, "Bio must be 500 characters or fewer"),
  is_hidden: z.boolean().default(false),
  height_cm: z
    .number()
    .int()
    .min(100)
    .max(250)
    .nullable()
    .optional()
    .transform((v) => bucketHeightCm(v)),
  weight_kg: z.number().int().min(30).max(300).nullable().optional(),
  share_height_weight: z.boolean().default(false),
});

export const TagSelectionSchema = z.object({
  tag_id: z.number().int().min(1).max(60),
  importance: z.number().int().min(1).max(3),
});

export const QuestionnaireSchema = z.object({
  hobbies: z.array(TagSelectionSchema).min(1, "Select at least 1 hobby"),
  activities: z.array(TagSelectionSchema).min(1, "Select at least 1 activity you love to do"),
  big_five_likert: z.array(z.number().int().min(1).max(5)).length(20),
  values: z.object({
    family_goals: z.number().min(0).max(1),
    ambition: z.number().min(0).max(1),
    religion_importance: z.number().min(0).max(1),
    diet: z.number().min(0).max(1),
    smoking: z.number().min(0).max(1),
    drinking: z.number().min(0).max(1),
    social_energy: z.number().min(0).max(1),
    weekend_style: z.number().min(0).max(1),
    financial_style: z.number().min(0).max(1),
  }),
  preferences: z
    .object({
      min_age: z.number().int().min(18).max(99),
      max_age: z.number().int().min(18).max(99),
      max_distance_km: z.number().int().min(1).max(20000),
      min_height_cm: z
        .number()
        .int()
        .min(100)
        .max(250)
        .nullable()
        .optional()
        .transform((v) => bucketHeightCm(v)),
      max_height_cm: z
        .number()
        .int()
        .min(100)
        .max(250)
        .nullable()
        .optional()
        .transform((v) => bucketHeightCm(v)),
      dealbreakers: z.record(z.string(), z.number().min(0).max(1)),
    })
    .refine((p) => p.max_age >= p.min_age, "max_age must be >= min_age")
    .refine(
      (p) =>
        p.min_height_cm == null ||
        p.max_height_cm == null ||
        p.max_height_cm >= p.min_height_cm,
      "max_height_cm must be >= min_height_cm"
    ),
});

export type SignupInput = z.infer<typeof SignupSchema>;
export type ProfileUpdateInput = z.infer<typeof ProfileUpdateSchema>;
export type QuestionnaireInput = z.infer<typeof QuestionnaireSchema>;
