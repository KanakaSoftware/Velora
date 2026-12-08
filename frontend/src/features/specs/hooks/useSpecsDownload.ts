import { toast } from 'sonner';
import { errorDetail, NOT_FOUND_STATUS } from '@/api/errorDetail';
import { documentsApi } from '@/features/runs/api/documentsApi';
import { useConflictDetail } from '@/features/settings/hooks/useConflictDetail';
import { saveBlob } from '@/lib/download';
import { useAppDispatch } from '@/store/hooks';
import type { DocumentSummary } from '@/types/api';
import { SPECS_COPY } from '../constants';
import { buildSpecsZip, type SpecFile } from '../lib/specsZip';

const MARKDOWN_TYPE = 'text/markdown;charset=utf-8';

/** Download all specs as a zip, or one file, each at its latest version. */
export function useSpecsDownload(runId: string, documents: DocumentSummary[], zipName: string) {
  const dispatch = useAppDispatch();
  const readConflict = useConflictDetail();

  async function fetchFile({ doc, file_name }: DocumentSummary): Promise<SpecFile> {
    const request = dispatch(documentsApi.endpoints.getDocument.initiate({ runId, doc }));
    try {
      return { fileName: file_name, markdown: await request.unwrap() };
    } finally {
      request.unsubscribe();
    }
  }

  async function withErrorToast(download: () => Promise<void>) {
    try {
      await download();
    } catch (error) {
      toast.error(readConflict(error) ?? errorDetail(error, NOT_FOUND_STATUS) ?? SPECS_COPY.downloadFailed);
    }
  }

  const downloadAll = () =>
    withErrorToast(async () => {
      const files = await Promise.all(documents.map(fetchFile));
      saveBlob(await buildSpecsZip(files), zipName);
    });

  const downloadFile = (summary: DocumentSummary) =>
    withErrorToast(async () => {
      const { fileName, markdown } = await fetchFile(summary);
      saveBlob(new Blob([markdown], { type: MARKDOWN_TYPE }), fileName);
    });

  return { downloadAll, downloadFile };
}
