import 'package:flutter_test/flutter_test.dart';
import 'package:transparent_ta/dl_rules.dart';

void main() {
  test('sanitize', () {
    expect(sanitizeName('a/b:c*.pdf'), 'a_b_c_.pdf');
    expect(sanitizeName('..hidden'), 'hidden');
    expect(sanitizeName('   '), 'download');
    expect(sanitizeName('${'x' * 200}.pdf').length, 120);
    expect(sanitizeName('${'x' * 200}.pdf').endsWith('.pdf'), true);
  });
  test('ext', () {
    expect(withExt('report', 'application/pdf'), 'report.pdf');
    expect(withExt('report.docx', 'application/pdf'), 'report.docx');
    expect(withExt('x', 'application/x-unknown'), 'x');
  });
  test('unique', () {
    final have = {'a.pdf', 'a (1).pdf'};
    expect(uniqueName('a.pdf', have.contains), 'a (2).pdf');
    expect(uniqueName('b.pdf', have.contains), 'b.pdf');
    expect(uniqueName('noext', {'noext'}.contains), 'noext (1)');
  });
  test('bytes', () {
    expect(fmtBytes(500), '500 B');
    expect(fmtBytes(2048), '2 KB');
    expect(fmtBytes(5 * 1048576), '5.0 MB');
  });
  test('nameFrom', () {
    expect(nameFrom(suggested: 'x.pdf'), 'x.pdf');
    expect(nameFrom(disposition: 'attachment; filename="m.pdf"'), 'm.pdf');
    expect(nameFrom(disposition: "attachment; filename*=UTF-8''%D9%85.pdf"), 'م.pdf');
    expect(nameFrom(url: 'https://a.com/api/files/7/doc.pdf'), 'doc.pdf');
    expect(nameFrom(), 'download');
  });
  test('kindOf', () {
    expect(kindOf('a.PNG'), 'image');
    expect(kindOf('x', 'video/mp4'), 'video');
    expect(kindOf('clip.mp4'), 'video');
    expect(kindOf('doc.pdf', 'application/pdf'), 'file');
  });
}
