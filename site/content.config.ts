import { defineCollection, type SchemaContext } from 'astro:content';
import { bangumiGlob } from './lib/bangumi-loader.mjs';
import { bangumiReviewsLoader } from './lib/bangumi-reviews-loader.mjs';
import { z } from 'astro/zod';

const articleSchema = ({ image }: SchemaContext) => z.object({
    id: z.string().optional(),
    title: z.string().trim().min(1).optional(),
    slug: z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_-]*$/),
    date: z.coerce.date(),
    tags: z.array(z.string().trim().min(1)).default([]),
    bgm: z.array(z.union([z.number().int().positive(), z.string().regex(/^(character|person):[1-9]\d*$/)])).default([]),
    draft: z.boolean().default(false),
    unlisted: z.boolean().default(false),
    pinned: z.boolean().default(false),
    toc: z.boolean().default(false),
    format: z.enum(['article', 'catalog']).default('article'),
    cover: image().optional(),
    source: z.discriminatedUnion('kind', [
      z.object({ kind: z.literal('gridea'), file: z.string(), url: z.url() }),
      z.object({ kind: z.literal('bangumi-index'), id: z.number().int().positive(), url: z.url(), updated_at: z.string() }),
      z.object({ kind: z.literal('bangumi-blog'), id: z.number().int().positive(), url: z.url(), username: z.string(), date_precision: z.literal('minute'), tags: z.array(z.string()) }),
    ]).optional(),
});

const posts = defineCollection({
  loader: bangumiGlob({
    pattern: import.meta.env.BLOG_SMOKE_TEST === '1'
      ? ['content/posts/**/index.md', 'tools/fixtures/posts/**/index.md']
      : 'content/posts/**/index.md',
    base: '.',
  }),
  schema: articleSchema,
});
const about = defineCollection({
  loader: bangumiGlob({ pattern: 'index.md', base: './content/about' }),
  schema: articleSchema,
});

const bangumiReviews = defineCollection({
  loader: bangumiReviewsLoader(),
  schema: ({ image }) => z.object({
    subjectId: z.number().int().positive(),
    title: z.string().min(1),
    chineseTitle: z.string(),
    type: z.enum(['book', 'anime', 'game', 'music', 'real']),
    url: z.url(),
    cover: image().optional(),
    rating: z.number().int().min(1).max(10).nullable(),
    comment: z.string(),
    date: z.iso.date(),
    tags: z.array(z.string().min(1)),
  }),
});

export const collections = { posts, about, bangumiReviews };
