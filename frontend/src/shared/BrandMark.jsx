import React from 'react';
import { Cross, Sprout } from 'lucide-react';
import './brand.css';

export default function BrandMark() {
  return <span className="maatra-mark" aria-hidden="true">
    <Cross fill="currentColor" />
    <Sprout />
  </span>;
}
