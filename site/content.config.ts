import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

const posts = defineCollection({
  loader: glob({ pattern: '**/index.md', base: './content/posts' }),
  schema: z.object({
    title: z.string().trim().min(1).optional(),
    slug: z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_-]*$/),
    date: z.coerce.date(),
    tags: z.array(z.string().trim().min(1)).default([]),
    bgm: z.array(z.number().int().positive()).default([]),
    draft: z.boolean().default(false),
  }),
});

export const collections = { posts };
