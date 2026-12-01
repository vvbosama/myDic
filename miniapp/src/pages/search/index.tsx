import { useState } from 'react';
import { Input, ScrollView, Text, View } from '@tarojs/components';
import Taro, { useLoad } from '@tarojs/taro';
import { useAppStore } from '@/store/useCoreStore';
import { lookupDictionary } from '@/services/mockDictionary';
import type { DictionaryEntry, ExpressionCard } from '@/types';
import './index.scss';

function cardPreview(card: ExpressionCard): string {
  return card.personalUnderstanding || card.meanings[0]?.content || card.notes || '已收藏表达';
}

export default function SearchPage() {
  const searchExpressions = useAppStore((state) => state.searchExpressions);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<ExpressionCard[]>([]);
  const [dictionaryResult, setDictionaryResult] = useState<DictionaryEntry | null>(null);
  const [searched, setSearched] = useState(false);
  const [loading, setLoading] = useState(false);

  const search = async (value: string) => {
    const clean = value.trim();
    if (!clean) return;
    setSearched(true);
    setLoading(true);
    setDictionaryResult(null);
    try {
      const items = await searchExpressions(clean);
      setResults(items);
      if (!items.length) setDictionaryResult(await lookupDictionary(clean));
    } catch {
      Taro.showToast({ title: '核心服务请求失败，请重试', icon: 'none' });
    } finally {
      setLoading(false);
    }
  };

  useLoad((params) => {
    if (params.q) {
      const value = decodeURIComponent(params.q);
      setQuery(value);
      void search(value);
    }
  });

  return <ScrollView scrollY className='page-scroll'>
    <View className='search-page'>
      <Input value={query} onInput={(event) => setQuery(event.detail.value)} onConfirm={() => void search(query)} confirmType='search' placeholder='搜索表达、释义、例句或笔记' className='search-page__input' />
      <Text className='search-page__tip'>会同时搜索你的表达、个人理解、Meaning、例句和笔记。</Text>
      {loading && <Text className='search-page__state'>搜索中…</Text>}
      {searched && !loading && results.length > 0 && <View className='search-results'>
        <Text className='search-results__title'>表达库结果 · {results.length}</Text>
        {results.map((card) => <View key={card.id} className='search-result' onClick={() => Taro.navigateTo({ url: `/pages/expression/index?id=${card.id}` })}>
          <Text className='search-result__text'>{card.text}</Text>
          <Text className='search-result__preview'>{cardPreview(card)}</Text>
          <Text className='search-result__meta'>访问 {card.accessCount || 0} 次 · {card.meanings.length} 个 Meaning</Text>
          <Text className='search-result__arrow'>→</Text>
        </View>)}
      </View>}
      {searched && !loading && !results.length && dictionaryResult && <View className='search-result' onClick={() => Taro.navigateTo({ url: `/pages/dictionary/index?expression=${encodeURIComponent(dictionaryResult.expression)}` })}>
        <Text className='search-result__status'>{dictionaryResult.found ? '词典结果' : '暂无词典结果'}</Text>
        <Text className='search-result__text'>{dictionaryResult.expression}</Text>
        <Text className='search-result__arrow'>→</Text>
      </View>}
    </View>
  </ScrollView>;
}
