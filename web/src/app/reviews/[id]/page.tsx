import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { ReviewScreen } from '@/components/review-screen';
import { read } from '@/lib/review/server';
import type { Meta, Review } from '@/lib/review/types';

export const metadata: Metadata = { title: '문구 검토' };

export default async function ReviewPage({ params }: PageProps<'/reviews/[id]'>) {
  const { id } = await params;
  const [review, meta] = await Promise.all([read<Review>(`reviews/${encodeURIComponent(id)}`), read<Meta>('meta')]);
  if (!review || !meta) notFound();
  return <ReviewScreen key={review.id} initial={review} meta={meta} />;
}
