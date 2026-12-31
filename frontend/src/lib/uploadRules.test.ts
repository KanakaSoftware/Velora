import { ACCEPTED_FILE_EXTENSIONS, COMPOSER_COPY, MAX_UPLOAD_BYTES } from '@/constants/composer';
import { checkFiles } from './uploadRules';

function fileOf(name: string, size = 1): File {
  const file = new File(['x'], name);
  Object.defineProperty(file, 'size', { value: size });
  return file;
}

describe('checkFiles', () => {
  it('accepts every listed type, whatever its case', () => {
    const files = [...ACCEPTED_FILE_EXTENSIONS.map((extension) => fileOf(`a${extension}`)), fileOf('SCOPE.XLSX')];
    expect(checkFiles(files, [])).toEqual({ accepted: files, problem: null });
  });

  it('names the files of other types and keeps the rest', () => {
    const notes = fileOf('notes.md');
    expect(checkFiles([fileOf('plan.doc'), notes, fileOf('prod.env')], [])).toEqual({
      accepted: [notes],
      problem: COMPOSER_COPY.unsupportedFiles('plan.doc, prod.env'),
    });
  });

  it('counts the files already added towards the size limit', () => {
    const small = fileOf('small.pdf', 1);
    const { accepted, problem } = checkFiles([fileOf('big.pdf', 2), small], [fileOf('a.pdf', MAX_UPLOAD_BYTES - 1)]);
    expect(accepted).toEqual([small]);
    expect(problem).toBe(COMPOSER_COPY.tooLargeFiles('big.pdf'));
  });
});
