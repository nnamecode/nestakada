/* Transient exact-source metadata accounting. No persistence or hash proof. */
import {MAX_BYTES,bytes,fail} from './rich_profile.mjs';

export const MAX_STAMP_BYTES = 16*1048576;
export function sourceMetadataBytes(exactHTML,stamp) {
  if (exactHTML == null && stamp == null) return 0;
  if (typeof exactHTML !== 'string' || typeof stamp !== 'string') fail('EDITOR_SOURCE_METADATA_INVALID');
  const sourceBytes = bytes(exactHTML), stampBytes = bytes(stamp);
  if (sourceBytes > MAX_BYTES || stampBytes > MAX_STAMP_BYTES) fail('EDITOR_SOURCE_METADATA_LIMIT');
  return sourceBytes+stampBytes;
}
export function boundedContentStamp(fragment) {
  const stamp = JSON.stringify(fragment.toJSON());
  if (typeof stamp !== 'string' || bytes(stamp) > MAX_STAMP_BYTES) fail('EDITOR_SOURCE_METADATA_LIMIT');
  return stamp;
}
