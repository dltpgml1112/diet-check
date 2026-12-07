import { Capture } from '@/components/capture';
import { StartForm } from '@/components/start-form';
import { read } from '@/lib/review/server';
import type { Meta, Sample } from '@/lib/review/types';

export default async function Home() {
  const [samples, meta] = await Promise.all([read<{ samples: Sample[] }>('samples'), read<Meta>('meta')]);
  const needsLogin = meta !== null && !meta.demo && !meta.user;
  const form = <StartForm samples={samples?.samples ?? []} needsLogin={needsLogin} />;
  return needsLogin ? <main>{form}</main> : <Capture>{form}</Capture>;
}
